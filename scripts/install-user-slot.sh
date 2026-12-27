#!/usr/bin/env bash
# Add the first built-in slot to a standard existing gateway.
set -euo pipefail
umask 077
[[ $EUID -eq 0 ]] || exit 2
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
lib=/usr/local/lib/30na-login
site=/etc/nginx/sites-available/30na-login-local
portal=/var/lib/30na-login/web/projects.html
socket=30na-user-management.socket
service=30na-user-management.service
exec 9>/run/lock/30na-login-install.lock
flock 9
[[ -f /etc/30na-login/local/ready && -f $site && ! -L $site && -f $portal && ! -L $portal ]]
grep -qx 'OAUTH2_PROXY_SET_XAUTHREQUEST=true' /etc/30na-login/local/proxy.env
backup=$(mktemp -d /var/backups/30na-login-users.XXXXXXXX)
cp -- "$site" "$backup/site.before"
cp -- "$portal" "$backup/portal.before"
python3 -B "$src/user_slot_plan.py" "$site" "$portal" "$backup"
cmp -s "$backup/site.before" "$site"
cmp -s "$backup/portal.before" "$portal"
install -m 0600 -o root -g root "$src/user_web.py" "$lib/user_web.py"
install -m 0644 -o root -g root "$src/deployment/$socket" "$src/deployment/$service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now "$socket"
if systemctl is-active --quiet "$service"; then systemctl restart "$service"; fi
socket_code=$(curl --noproxy '*' -sS --max-time 8 \
    --unix-socket /run/30na-user-management.sock -o /dev/null -w '%{http_code}' \
    http://localhost/user-management/) || socket_code=000
if [[ $socket_code != 403 ]]; then
    printf 'Private user-management socket: HTTP %s, expected 403. No route changes applied.\n' "$socket_code" >&2
    exit 2
fi

restore() {
    local rc=$?
    if (( rc == 0 )); then return; fi
    set +e
    install -m 0644 "$backup/site.before" "$site"
    install -m 0644 "$backup/portal.before" "$portal"
    nginx -t && systemctl reload nginx
    printf 'User management route installation failed. Backup: %s\n' "$backup" >&2
}
(
    cd -- "$src"
    python3 -B -c 'from user_admin import configure_logout_return; configure_logout_return()'
)
trap restore EXIT
install -m 0644 "$backup/site.after" "$site"
nginx -t
systemctl reload nginx
domain=$(sed -n 's/^domain=//p' /etc/30na-login/local/installation)
for attempt in {1..6}; do
    code=$(curl --noproxy '*' -sS --max-time 5 --resolve "$domain:443:127.0.0.1" \
        -H 'X-30NA-Owner-Email: untrusted' -o /dev/null -w '%{http_code}' \
        "https://$domain/user-management/") || code=000
    printf 'User-management ingress check %s/6: HTTP %s (expected 302)\n' "$attempt" "$code"
    [[ $code == 302 ]] && break
    if (( attempt < 6 )); then sleep 2; fi
done
[[ $code == 302 ]]
expected_logout="302 https://$domain/id/realms/30na/protocol/openid-connect/logout?client_id=30na-gateway&post_logout_redirect_uri=https%3A%2F%2F$domain%2Flogin%2F"
for attempt in {1..6}; do
    logout=$(curl -q --noproxy '*' -sS --max-time 5 --resolve "$domain:443:127.0.0.1" \
        -o /dev/null -w '%{http_code} %{redirect_url}' "https://$domain/logout/") || logout=000
    [[ $logout == "$expected_logout" ]] && break
    if (( attempt < 6 )); then sleep 2; fi
done
if [[ $logout != "$expected_logout" ]]; then
    printf 'Projects sign-out route did not redirect to local Keycloak (HTTP %s).\n' "${logout%% *}" >&2
    exit 2
fi
return_check=$(curl -q --noproxy '*' -sS --max-time 8 --resolve "$domain:443:127.0.0.1" \
    -o /dev/null -w '%{http_code} %{redirect_url}' "${expected_logout#302 }") || return_check=000
case "$return_check" in
    "302 https://$domain/login/"|"303 https://$domain/login/") ;;
    *)
        printf 'Keycloak did not return anonymous sign-out to Login (HTTP %s).\n' "${return_check%% *}" >&2
        exit 2
        ;;
esac
install -m 0644 "$backup/portal.after" "$portal"
trap - EXIT
printf 'User management: https://%s/user-management/\nBackup: %s\n' "$domain" "$backup"
