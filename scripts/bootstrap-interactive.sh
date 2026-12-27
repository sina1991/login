#!/usr/bin/env bash
# Download the selected Login revision and run its installer on the SSH tty.
set -Eeuo pipefail

prepare_checkout() (
    local revision=$1 base=$2 checkout work
    checkout="$base/$revision"
    if [[ ! -e $base && ! -L $base ]]; then
        install -d -m 0755 "$base"
    fi
    [[ -d $base && ! -L $base && $(stat -c '%u' "$base") == 0 ]]
    local permissions
    permissions=$(stat -c '%a' "$base")
    (( (8#$permissions & 022) == 0 ))
    exec 9>/run/lock/30na-login-checkout.lock
    flock 9
    if [[ ! -e $checkout && ! -L $checkout ]]; then
        work=$(mktemp -d "$base/.checkout.XXXXXXXX")
        trap 'rm -rf -- "$work"' EXIT
        git -C "$work" init -q
        git -C "$work" fetch --no-tags --depth=1 https://github.com/sina1991/login.git "$revision"
        git -C "$work" checkout -q --detach FETCH_HEAD
        [[ $(git -C "$work" rev-parse HEAD) == "$revision" ]]
        mv -T -- "$work" "$checkout"
    fi
    if [[ ! -d $checkout || -L $checkout || $(stat -c '%u' "$checkout") != 0 ||
          $(git -C "$checkout" rev-parse HEAD) != "$revision" ||
          -n $(git -C "$checkout" status --porcelain) ]]; then
        printf 'The retained Login checkout does not match the requested clean revision.\n' >&2
        exit 2
    fi
)

main() {
    if [[ $EUID -ne 0 || $# -lt 1 || $# -gt 2 || ! ${1:-} =~ ^[0-9a-f]{40}$ ]]; then
        printf 'Run as root with the full Login commit SHA and optional domain.\n' >&2
        exit 2
    fi
    if ! { test -t 3 && test -t 4; } 3</dev/tty 4>/dev/tty; then
        printf 'An interactive SSH terminal is required.\n' >&2
        exit 2
    fi
    source /etc/os-release
    if [[ $ID != ubuntu || $VERSION_ID != 24.04 || $(uname -m) != x86_64 ||
          ! -d /run/systemd/system ]]; then
        printf 'Expected Ubuntu 24.04 amd64 with systemd.\n' >&2
        exit 2
    fi

    umask 077
    export PYTHONDONTWRITEBYTECODE=1
    export DEBIAN_FRONTEND=noninteractive
    if ! command -v git >/dev/null; then
        apt-get update
        apt-get install -y --no-install-recommends git ca-certificates
    fi

    local source_base=/opt/30na-login
    prepare_checkout "$1" "$source_base"
    local checkout="$source_base/$1"
    shift
    exec bash "$checkout/install.sh" --interactive "$@" </dev/tty >/dev/tty
}

# Keep the call last so bash reads the entire definition before doing any work.
main "$@"
