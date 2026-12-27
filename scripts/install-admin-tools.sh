#!/usr/bin/env bash
# Install administration commands on a new or existing 30nA Login host.
set -euo pipefail
umask 077
[[ $EUID -eq 0 && -f /etc/30na-login/local/ready ]] ||
    { echo "A completed Shared Login installation and root are required." >&2; exit 2; }

src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
lib=/usr/local/lib/30na-login
slots=/etc/30na-login/slots.d
for path in "$lib" "$slots"; do
    if [[ -e $path || -L $path ]]; then
        [[ -d $path && ! -L $path && $(stat -c '%u:%a' "$path") == 0:700 ]] || exit 2
    fi
done
install -d -m 0700 -o root -g root "$lib" "$slots"
install -m 0600 -o root -g root "$src"/{user_admin,bootstrap,gateway,registry,mt5_gateway_plan}.py "$lib/"
install -m 0600 -o root -g root "$src"/deployment/linux-mt5-dashboard.{service,socket} "$lib/"
install -m 0700 -o root -g root "$src/scripts/install-mt5dashboard-slot.sh" "$slots/mt5dashboard.sh"
install -m 0755 -o root -g root "$src/scripts/login-slots.sh" /usr/local/sbin/mt5-login-slots
wrapper=$(mktemp)
trap 'rm -f -- "$wrapper"' EXIT
cat > "$wrapper" <<'WRAPPER'
#!/bin/sh
exec /usr/bin/python3 -EsB /usr/local/lib/30na-login/user_admin.py "$@"
WRAPPER
install -m 0755 -o root -g root "$wrapper" /usr/local/sbin/mt5-login-adduser

bash "$src/scripts/install-user-slot.sh"
