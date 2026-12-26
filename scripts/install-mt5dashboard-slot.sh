#!/usr/bin/env bash
# Add the owner-only dashboard to an existing standard 30nA gateway.
set -Eeuo pipefail
umask 077

[[ $EUID -eq 0 ]] || exit 2
lib=/usr/local/lib/30na-login
owner=/etc/30na-login/mt5-owner.env
private=/etc/30na-login/local
site=/etc/nginx/sites-available/30na-login-local
portal=/var/lib/30na-login/web/projects.html
db=/var/lib/30na-login/projects.sqlite3
unit_dir=/etc/systemd/system
service=linux-mt5-dashboard.service
socket=linux-mt5-dashboard.socket

exec 9>/run/lock/30na-login-install.lock
flock 9
[[ -f $private/ready && -f $site && ! -L $site && -f $portal && ! -L $portal ]]
runtime=linux-mt5
if [[ -f /etc/30na-mt5-linux ]]; then
    runtime=mt5-linux
    [[ -s /var/lib/linux-mt5-fresh/complete ]] || { echo "Verify both MT5 accounts first."; exit 2; }
fi
if [[ ! -x /home/$runtime/.local/bin/mt5-dashboard ]]; then
    echo "Install the Linux-MT5 runtime first." >&2
    exit 2
fi
if [[ ! -f $owner || -L $owner || $(stat -c '%u:%a' "$owner") != 0:600 ||
      $(wc -l < "$owner") -ne 1 ]] || ! grep -Eq '^MT5_LOGIN_SUBJECT=[A-Za-z0-9._@:+-]+$' "$owner"; then
    echo "Set the verified owner subject in /etc/30na-login/mt5-owner.env. See docs/linux-mt5.md." >&2
    exit 2
fi
grep -qx 'OAUTH2_PROXY_SET_XAUTHREQUEST=true' "$private/proxy.env"
for unit in "$service" "$socket"; do
    if [[ -e $unit_dir/$unit || -L $unit_dir/$unit ]] ||
       systemctl cat "$unit" >/dev/null 2>&1; then
        printf 'Dashboard unit already exists: %s. Use the existing deployment guide.\n' "$unit" >&2
        exit 2
    fi
done
domain=$(sed -n 's/^domain=//p' "$private/installation")
nginx -t
parent=$(mktemp -d /var/backups/30na-mt5.XXXXXXXX)
plan="$parent/plan"
python3 -B "$lib/mt5_gateway_plan.py" --domain "$domain" --site "$site" --portal "$portal" --db "$db" --output "$plan"
cmp -s "$site" "$plan/site.before"
cmp -s "$portal" "$plan/portal.before"

rollback() {
    local rc=$?
    if (( rc == 0 )); then return; fi
    set +e
    install -m 0644 "$plan/site.before" "$site"
    install -m 0644 "$plan/portal.before" "$portal"
    nginx -t && systemctl reload nginx
    systemctl disable --now "$socket"
    systemctl stop "$service"
    rm -f -- "$unit_dir/$service" "$unit_dir/$socket"
    systemctl daemon-reload
    printf 'Slot installation failed. Inspect backup: %s\n' "$plan" >&2
}
trap rollback EXIT
sed -e "s|^User=linux-mt5$|User=$runtime|" -e "s|/home/linux-mt5/|/home/$runtime/|g" \
    -e "s|^WorkingDirectory=/home/linux-mt5$|WorkingDirectory=/home/$runtime|" "$lib/$service" >"$plan/$service"
install -m 0644 "$plan/$service" "$lib/$socket" "$unit_dir/"
systemctl daemon-reload
systemctl enable --now "$socket"
systemctl is-active --quiet "$socket"
code=$(runuser -u www-data -- curl -q --noproxy '*' -sS --max-time 10 --unix-socket /run/linux-mt5-dashboard.sock -o /dev/null -w '%{http_code}' http://localhost/)
[[ $code == 403 ]]
install -m 0644 "$plan/site.after" "$site"
nginx -t
systemctl reload nginx
url="https://$domain/linux-mt5/"
for route in "$url" "${url}api/status"; do
    for attempt in {1..6}; do
        code=$(curl --noproxy '*' -sS --max-time 5 --resolve "$domain:443:127.0.0.1" \
            -H 'X-MT5-Subject: untrusted' -o /dev/null -w '%{http_code}' "$route") || code=000
        printf 'Dashboard ingress check %s/6: HTTP %s (expected 302)\n' "$attempt" "$code"
        [[ $code == 302 ]] && break
        if (( attempt < 6 )); then sleep 2; fi
    done
    [[ $code == 302 ]]
done
install -m 0644 "$plan/portal.after" "$portal"
python3 -B "$lib/registry.py" --db "$db" register linux-mt5 Linux-MT5 "$url"
trap - EXIT
printf 'Dashboard published at %s\nVerify the owner and non-owner sessions before acceptance.\nBackup: %s\n' "$url" "$plan"
