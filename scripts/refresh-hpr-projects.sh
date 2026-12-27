#!/usr/bin/env bash
# Refresh the static Projects page of an existing 30nA gateway.
set -Eeuo pipefail

[[ $EUID -eq 0 ]] || { printf 'Run as root.\n' >&2; exit 1; }
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
state=/var/lib/30na-login
installation=/etc/30na-login/local/installation
live="$state/web/projects.html"
[[ -f $installation && -f $live && -f $state/projects.sqlite3 ]] || {
    printf 'An existing 30nA gateway installation is required.\n' >&2; exit 1;
}
exec 9>/run/lock/30na-login-install.lock
flock 9
domain=$(sed -n 's/^domain=//p' "$installation")
work=$(mktemp -d)
staged=
cleanup() {
    rm -rf -- "$work"
    if [[ -n $staged ]]; then rm -f -- "$staged"; fi
}
trap cleanup EXIT
python3 "$repo/gateway.py" --domain "$domain" --db "$state/projects.sqlite3" --output "$work/rendered"
grep -Fq "https://$domain/hpr-historical-data/research-pipeline/stages/final_report" "$work/rendered/projects.html" || {
    printf 'Register the local HPR Historical Data project before refreshing.\n' >&2; exit 1;
}
if cmp -s "$live" "$work/rendered/projects.html"; then
    printf 'Projects page already current.\n'
    exit 0
fi
backup=$(mktemp "$state/projects.html.before-pipeline.XXXXXXXX")
install -m 0600 "$live" "$backup"
staged=$(mktemp "$state/web/.projects.html.XXXXXXXX")
install -m 0644 "$work/rendered/projects.html" "$staged"
mv -fT -- "$staged" "$live"
printf 'Projects page updated. Backup: %s\n' "$backup"
