#!/usr/bin/env bash
# Run root-installed, project-specific installers after Shared Login is ready.
set -euo pipefail

[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 2; }
[[ -f /etc/30na-login/local/ready ]] || { echo "Shared Login is incomplete." >&2; exit 2; }

slots=/etc/30na-login/slots.d
[[ -d $slots && ! -L $slots && $(stat -c '%u:%a' "$slots") == 0:700 ]] || exit 2
shopt -s nullglob
available=()
for handler in "$slots/"*.sh; do
    id=${handler##*/}
    id=${id%.sh}
    [[ $id =~ ^[a-z][a-z0-9-]{0,62}$ && -f $handler && ! -L $handler &&
       $(stat -c '%u:%a' "$handler") == 0:700 ]] || continue
    available+=("$id")
done

if (( $# == 0 )); then
    printf 'Available project slots:\n'
    if (( ${#available[@]} == 0 )); then
        printf 'No slot installers are registered. See the project integration guide.\n'
        exit 0
    fi
    printf '  %s\n' "${available[@]}"
    printf 'Enter slot names separated by spaces, or press Enter to finish: '
    read -r -a selected || exit 0
else
    selected=("$@")
fi

declare -A seen=()
for id in "${selected[@]}"; do
    [[ $id =~ ^[a-z][a-z0-9-]{0,62}$ ]] || { echo "Invalid slot name." >&2; exit 2; }
    printf '%s\n' "${available[@]}" | grep -Fxq -- "$id" ||
        { printf 'Slot unavailable: %s\n' "$id" >&2; exit 2; }
    [[ -z ${seen[$id]+x} ]] || { printf 'Duplicate slot: %s\n' "$id" >&2; exit 2; }
    seen[$id]=1
done
for id in "${selected[@]}"; do
    printf 'Installing slot: %s\n' "$id"
    /bin/bash "$slots/$id.sh"
done
