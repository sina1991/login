#!/usr/bin/env bash
# Refresh only the authenticated projects page for an existing installation.
set -Eeuo pipefail

[[ $EUID == 0 ]] || { printf '%s\n' 'Run as root.' >&2; exit 1; }
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
private=/etc/30na-login/local
state=/var/lib/30na-login
[[ -f $private/ready && -f $state/web/projects.html ]] ||
    { printf '%s\n' 'An existing 30nA Login portal is required.' >&2; exit 1; }

exec 9>/run/lock/30na-login-install.lock
flock 9
domain=$(sed -n 's/^domain=//p' "$private/installation")
work=$(mktemp -d "$state/.strategy-guide.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
curl -fsS --max-time 10 http://127.0.0.1:8767/research/strategy-guides >"$work/guide.html"
grep -Eq 'data-guide-count="[0-9]+"' "$work/guide.html" ||
    { printf '%s\n' 'Update HPR Test to the catalog version first.' >&2; exit 1; }
python3 "$repo/gateway.py" --db "$state/projects.sqlite3" --domain "$domain" --output "$work/rendered"
grep -Fq "https://$domain/hprtest/research/strategy-guides" "$work/rendered/projects.html" ||
    { printf '%s\n' 'HPR Test must be registered in the local project catalog.' >&2; exit 1; }
install -m 0644 "$work/rendered/projects.html" "$work/projects.html"
mv -fT "$work/projects.html" "$state/web/projects.html"
printf 'Projects: https://%s/projects/\n' "$domain"
