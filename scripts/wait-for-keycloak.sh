#!/usr/bin/env bash
# Readiness means that the exact expected realm and public issuer are available.
# No container restarts, credential regeneration or relaxed HTTP/TLS checks.
wait_for_keycloak() {
    local domain=$1 attempts=${2:-120} delay=${3:-5} attempt
    local expected="https://$domain/id/realms/30na"
    for ((attempt=1; attempt<=attempts; attempt++)); do
        if curl -fsS --max-time 3 -H 'X-Forwarded-Proto: https' \
            'http://127.0.0.1:4181/id/realms/30na/.well-known/openid-configuration' 2>/dev/null |
            python3 -c 'import json,sys; sys.exit(json.load(sys.stdin)["issuer"] != sys.argv[1])' "$expected" 2>/dev/null; then
            printf 'Keycloak realm ready (attempt %s/%s).\n' "$attempt" "$attempts"
            return 0
        fi
        printf 'Waiting for Keycloak realm: %s/%s\n' "$attempt" "$attempts"
        if ((attempt < attempts)); then sleep "$delay"; fi
    done
    return 1
}
