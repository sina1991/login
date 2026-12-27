#!/usr/bin/env bash
# Run from a reviewed login checkout on the target Ubuntu host.
set -Eeuo pipefail
umask 077

fail() { printf '%s\n' "$*" >&2; exit 1; }
progress() { printf '[%3d%%] %s\n' "$1" "$2"; }
[[ $EUID == 0 ]] || fail 'Run as root.'
. /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 && -d /run/systemd/system ]] ||
    fail 'Ubuntu 24.04 with systemd is required.'
if [[ ${1:-} == --interactive ]]; then
    shift
    exec python3 -EsB "$(dirname "$0")/interactive.py" "$@"
fi
case "$#" in
    1|2)
        domain=$1
        acme_email=
        operator="operator@$domain"
        hpr=${2:-}
        ;;
    3|4)
        domain=$1
        acme_email=$2
        operator=$3
        hpr=${4:-}
        ;;
    *) fail 'Usage: sudo bash install.sh DOMAIN [ACME_EMAIL OPERATOR_EMAIL] [--hpr|--hpr-research|--hprtest|--hpr-eurousd|--hpr-eurusd-test|--hpr-historical-data]' ;;
esac
[[ -z $hpr || $hpr == --hpr || $hpr == --hpr-research || $hpr == --hprtest || $hpr == --hpr-eurousd || $hpr == --hpr-eurusd-test || $hpr == --hpr-historical-data ]] || fail 'Unknown installation option.'
source_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd "$source_dir"
source "$source_dir/scripts/wait-for-keycloak.sh"
progress 0 "Checking host and configuration..."
python3 - "$domain" "$acme_email" "$operator" <<'PY'
import sys
from bootstrap import email_address
from gateway import hostname
hostname(sys.argv[1])
if sys.argv[2]:
    email_address(sys.argv[2])
email_address(sys.argv[3])
PY

exec 9>/run/lock/30na-login-install.lock
flock 9
private=/etc/30na-login/local
state=/var/lib/30na-login
db="$state/projects.sqlite3"
site=/etc/nginx/sites-available/30na-login-local
enabled=/etc/nginx/sites-enabled/30na-login-local
if [[ -d $private ]]; then
    printf 'domain=%s\noperator=%s\n' "$domain" "$operator" |
        cmp --silent - "$private/installation" || fail 'Existing installation has different settings.'
fi
if [[ $hpr == --hpr-eurusd-test ]]; then
    [[ -f $private/ready && -f $site && -L $enabled && $(readlink "$enabled") == "$site" ]] ||
        fail 'An existing shared login gateway is required.'
    python3 register_eurusd_test.py "$domain" "$site" "$state/web/projects.html" "$db"
    exit 0
fi
extra_project=
case "$hpr" in
    --hprtest) extra_project=hprtest; extra_title=HPR-Test; extra_port=8767 ;;
    --hpr-eurousd) extra_project=hpr-eurousd; extra_title='HPR EUR/USD'; extra_port=8768 ;;
    --hpr-historical-data) extra_project=hpr-historical-data; extra_title='HPR Historical Data'; extra_port=8769 ;;
esac
if [[ -n $extra_project ]]; then
    [[ -f $private/ready && -f $private/hpr-research ]] ||
        fail 'An existing shared login with HPR Research is required.'
    curl -fsS --max-time 5 "http://127.0.0.1:$extra_port/research/status" |
        python3 -c 'import json,sys; assert "count" in json.load(sys.stdin)' ||
        fail "Start $extra_project on 127.0.0.1:$extra_port first."
fi
if [[ -n $hpr && -z $extra_project ]]; then
    curl -fsS --max-time 5 http://127.0.0.1:18080/health |
        python3 -c 'import json,sys; assert json.load(sys.stdin)["service"] == "hpr-gold-data"' ||
        fail 'Start the local HPR service before registering it.'
fi

research=()
if [[ $hpr == --hpr-research || -f $private/hpr-research ]]; then
    curl -fsS --max-time 5 http://127.0.0.1:8766/research/status |
        python3 -c 'import json,sys; assert "count" in json.load(sys.stdin)' ||
        fail 'Start the HPR research dashboard on 127.0.0.1:8766 first.'
    research=(--research)
fi

progress 10 "Installing Nginx, Certbot and Docker..."
apt-get update
apt-get install -y nginx certbot docker.io docker-compose-v2 curl ca-certificates
systemctl enable --now docker nginx
nginx -t
if [[ ! -e $enabled ]]; then
    [[ ! -e $site && ! -L $site ]] || fail 'The login site already exists. Review it before retrying.'
    nginx -T 2>/dev/null | python3 -c '
import re,sys
domain=sys.argv[1]
for names in re.findall(r"(?m)^\s*server_name\s+([^;]+);", sys.stdin.read()):
    if domain in names.split():
        sys.exit("The domain already has an Nginx server block.")
' "$domain"
fi

progress 25 "Preparing protected configuration and database registry..."
install -d -m 0700 /etc/30na-login
if [[ ! -d $private ]]; then
    staging=$(mktemp -d /etc/30na-login/bootstrap.XXXXXXXX)
    trap 'rm -rf -- "$staging"' EXIT
    bootstrap_options=()
    if [[ ${LOGIN_INTERACTIVE:-} == 1 ]]; then bootstrap_options+=(--interactive); fi
    python3 bootstrap.py "${bootstrap_options[@]}" --directory "$staging/config" --domain "$domain" --operator "$operator"
    install -m 0600 deployment/compose.yaml "$staging/config/compose.yaml"
    mv "$staging/config" "$private"
fi
compose=(docker compose --project-name 30na-login --project-directory "$private" --file "$private/compose.yaml")
if [[ -f $private/ready ]]; then
    docker volume inspect 30na-login_postgres >/dev/null ||
        fail 'The existing Keycloak database volume is missing.'
fi

install -d -m 0711 "$state"
install -d -m 0755 "$state/acme" "$state/web"
python3 registry.py --db "$db" init
[[ ! -L $enabled || $(readlink "$enabled") == "$site" ]] || fail 'Unexpected existing Nginx site link.'

work=$(mktemp -d)
trap 'rm -rf -- "$work"; if [[ -n ${staging:-} ]]; then rm -rf -- "$staging"; fi' EXIT
cat >"$work/http.conf" <<NGINX
server {
    listen 80;
    listen [::]:80;
    server_name $domain;
    location ^~ /.well-known/acme-challenge/ { root $state/acme; }
    location / { return 308 https://$domain\$request_uri; }
}
NGINX
apply_site() {
    local config=$1
    if [[ -e $site ]]; then cp -- "$site" "$work/previous.conf"; else rm -f -- "$work/previous.conf"; fi
    install -m 0644 "$config" "$site"
    ln -sfn "$site" "$enabled"
    if ! nginx -t || ! systemctl reload nginx; then
        if [[ -f $work/previous.conf ]]; then
            install -m 0644 "$work/previous.conf" "$site"
        else
            rm -f -- "$enabled" "$site"
        fi
        nginx -t && systemctl reload nginx
        fail 'Nginx change failed and was rolled back.'
    fi
}
if [[ ! -e $enabled ]]; then apply_site "$work/http.conf"; fi
acme_contact=(--register-unsafely-without-email)
if [[ -n $acme_email ]]; then acme_contact=(--email "$acme_email"); fi
progress 35 "Obtaining or reusing the HTTPS certificate..."
certbot certonly --non-interactive --agree-tos "${acme_contact[@]}" --webroot \
    --webroot-path "$state/acme" --cert-name "$domain" --domain "$domain" --keep-until-expiring

progress 45 "Starting PostgreSQL and Keycloak..."
"${compose[@]}" up -d db keycloak
issuer_path=/id/realms/30na/.well-known/openid-configuration
progress 60 "Waiting for Keycloak realm (bounded cold-start wait)..."
if ! wait_for_keycloak "$domain"; then
    "${compose[@]}" ps >&2 || true
    docker inspect --format 'State={{.State.Status}} OOM={{.State.OOMKilled}} Exit={{.State.ExitCode}} Restarts={{.RestartCount}}' 30na-login-keycloak-1 >&2 || true
    fail 'Keycloak did not become ready; existing configuration and database were retained. Review container diagnostics before retrying.'
fi


if [[ -n $extra_project ]]; then
    python3 registry.py --db "$db" register "$extra_project" "$extra_title" "https://$domain/$extra_project/"
elif [[ -n $hpr ]]; then
    python3 registry.py --db "$db" register hpr HPR "https://$domain/hpr/"
fi
progress 75 "Rendering the HTTPS gateway and project portal..."
if [[ -f $private/interactive ]]; then research+=(--interactive); fi
python3 gateway.py "${research[@]}" --db "$db" --domain "$domain" --local-issuer --output "$work/rendered"
for page in "$work/rendered/"*.html; do
    install -m 0644 "$page" "$state/web/${page##*/}.new"
    mv -fT "$state/web/${page##*/}.new" "$state/web/${page##*/}"
done
# The generated auth subrequest uses this socket before the public readiness probe.
install -d -m 0700 /usr/local/lib/30na-login
install -m 0600 user_web.py user_admin.py gateway.py bootstrap.py registry.py /usr/local/lib/30na-login/
install -m 0644 deployment/30na-user-management.{socket,service} /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now 30na-user-management.socket
if systemctl is-active --quiet 30na-user-management.service; then
    systemctl restart 30na-user-management.service
fi
cat "$work/http.conf" "$work/rendered/nginx.conf" >"$work/final.conf"
apply_site "$work/final.conf"

curl -fsS --max-time 15 "https://$domain$issuer_path" |
    python3 -c 'import json,sys; assert json.load(sys.stdin)["issuer"] == sys.argv[1]' \
        "https://$domain/id/realms/30na" || fail 'Public issuer validation failed.'
# Preserve the existing proxy secrets and enable the verified account response header.
python3 - "$private/proxy.env" <<'PROXY_ENV'
from pathlib import Path
from tempfile import NamedTemporaryFile
import sys

path = Path(sys.argv[1])
setting = "OAUTH2_PROXY_SET_XAUTHREQUEST=true"
original = path.read_text()
lines = [line for line in original.splitlines()
         if line.split("=", 1)[0].strip() != "OAUTH2_PROXY_SET_XAUTHREQUEST"]
updated = "\n".join([*lines, setting]) + "\n"
if updated != original:
    staged = None
    try:
        with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as handle:
            staged = Path(handle.name)
            handle.write(updated)
        staged.replace(path)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)
PROXY_ENV
progress 85 "Starting OAuth2 Proxy..."
"${compose[@]}" up -d oauth2-proxy
status=
for attempt in {1..30}; do
    status=$(curl -sS --max-time 3 -o /dev/null -w '%{http_code}' \
        "https://$domain/projects/" 2>/dev/null || :)
    [[ $status == 302 ]] && break
    sleep 1
done
[[ $status == 302 ]] || fail 'Unauthenticated portal check failed.'
if [[ -n $hpr && -z $extra_project ]]; then
    status=$(curl -sS --max-time 5 -o /dev/null -w '%{http_code}' "https://$domain/hpr/api/v1/price")
    [[ $status == 401 ]] || fail 'Unauthenticated HPR API check failed.'
fi
if [[ -n $extra_project ]]; then
    status=$(curl -sS --max-time 5 -o /dev/null -w '%{http_code}' "https://$domain/$extra_project/")
    [[ $status == 302 ]] || fail 'Unauthenticated research project page check failed.'
    status=$(curl -sS --max-time 5 -o /dev/null -w '%{http_code}' "https://$domain/$extra_project/research/status")
    [[ $status == 401 ]] || fail 'Unauthenticated research project API check failed.'
fi
if [[ $extra_project == hprtest || $extra_project == hpr-historical-data ]]; then
    status=$(curl -sS --max-time 5 -o /dev/null -w '%{http_code}' \
        -H 'X-HPR-User: untrusted' "https://$domain/$extra_project/research/chart-preferences")
    [[ $status == 401 ]] || fail 'Unauthenticated HPR Test chart preferences check failed.'
fi
progress 95 "Enabling certificate renewal..."
install -d -m 0755 /etc/letsencrypt/renewal-hooks/deploy
cat > /etc/letsencrypt/renewal-hooks/deploy/30na-login-nginx <<'HOOK'
#!/bin/sh
set -eu
nginx -t
systemctl reload nginx
HOOK
chmod 0755 /etc/letsencrypt/renewal-hooks/deploy/30na-login-nginx
systemctl enable --now certbot.timer
if [[ $hpr == --hpr-research ]]; then touch "$private/hpr-research"; fi
touch "$private/ready"
flock -u 9
exec 9>&-
bash "$source_dir/scripts/install-admin-tools.sh"
if [[ -f $private/interactive ]]; then
    printf 'Gateway ready. Browser approval required.\n'
    exit 0
fi
progress 100 "Shared Login installation verified"
printf 'Portal: https://%s/projects/\nInitial operator credentials: %s/initial-account\n' "$domain" "$private"

printf 'Add a user: sudo mt5-login-adduser EMAIL\n'
printf 'Project slots: sudo mt5-login-slots\n'
if [[ -z $hpr && -t 0 && -t 1 ]]; then
    /usr/local/sbin/mt5-login-slots || echo "Shared Login is ready. Rerun mt5-login-slots after correcting the slot error."
fi
