"""Generate private configuration for a local Keycloak installation."""

import argparse
import base64
import json
from pathlib import Path
import re
import secrets

from gateway import hostname, LOGIN_PATH, LOGOUT_REDIRECT_ATTRIBUTE


def email_address(value):
    if not re.fullmatch(r"[a-zA-Z0-9._+%-]+", value.partition("@")[0]):
        raise argparse.ArgumentTypeError("Invalid operator email.")
    hostname(value.partition("@")[2].lower())
    return value


def write_env(path, values):
    path.write_text("".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8")


def provision(directory, domain, operator, *, interactive=False):
    password = secrets.token_urlsafe(27)
    admin = secrets.token_urlsafe(27)
    client = secrets.token_urlsafe(32)
    database = secrets.token_urlsafe(32)
    origin = f"https://{domain}"
    directory.mkdir(mode=0o700)
    write_env(directory / "postgres.env", {
        "POSTGRES_USER": "keycloak", "POSTGRES_DB": "keycloak", "POSTGRES_PASSWORD": database,
    })
    write_env(directory / "keycloak.env", {
        "KC_DB": "postgres", "KC_DB_URL": "jdbc:postgresql://db:5432/keycloak",
        "KC_DB_USERNAME": "keycloak", "KC_DB_PASSWORD": database,
        "KC_HOSTNAME": f"{origin}/id", "KC_HTTP_RELATIVE_PATH": "/id",
        "KC_HTTP_ENABLED": "true", "KC_PROXY_HEADERS": "xforwarded",
        "KC_BOOTSTRAP_ADMIN_USERNAME": "bootstrap-admin", "KC_BOOTSTRAP_ADMIN_PASSWORD": admin,
    })
    write_env(directory / "proxy.env", {
        "OAUTH2_PROXY_OIDC_ISSUER_URL": f"{origin}/id/realms/30na",
        "OAUTH2_PROXY_CLIENT_ID": "30na-gateway", "OAUTH2_PROXY_CLIENT_SECRET": client,
        "OAUTH2_PROXY_COOKIE_SECRET": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii"),
        "OAUTH2_PROXY_REDIRECT_URL": f"{origin}/oauth2/callback",
        "OAUTH2_PROXY_EMAIL_DOMAINS": operator.split("@")[1].lower(),
        "OAUTH2_PROXY_SCOPE": "openid profile email",
        "OAUTH2_PROXY_SET_XAUTHREQUEST": "true",
    })
    realm = {
        "realm": "30na", "enabled": True, "sslRequired": "all",
        "registrationAllowed": False, "resetPasswordAllowed": False, "bruteForceProtected": True,
        "clients": [{
            "clientId": "30na-gateway", "enabled": True, "protocol": "openid-connect",
            "publicClient": False, "secret": client, "standardFlowEnabled": True,
            "directAccessGrantsEnabled": False, "redirectUris": [f"{origin}/oauth2/callback"],
            "attributes": {"pkce.code.challenge.method": "S256",
                           LOGOUT_REDIRECT_ATTRIBUTE: origin + LOGIN_PATH},
        }],
        "users": [{
            "username": operator, "email": operator, "enabled": True, "emailVerified": True,
            "firstName": "30nA", "lastName": "Operator",
            "credentials": [{"type": "password", "value": password, "temporary": True}],
        }],
    }
    if interactive:
        # Create the owner via loopback after import. No Linux password in the realm file.
        realm["users"] = []
        realm["passwordPolicy"] = "passwordHistory(1)"
        (directory / "interactive").touch(mode=0o600)
    # The container can read the import file through its bind mount. The parent stays root-only.
    realm_file = directory / "30na-realm.json"
    realm_file.write_text(json.dumps(realm), encoding="utf-8")
    realm_file.chmod(0o644)
    if not interactive:
        write_env(directory / "initial-account", {"username": operator, "temporary_password": password})
    write_env(directory / "installation", {"domain": domain, "operator": operator})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--domain", type=hostname, required=True)
    parser.add_argument("--operator", type=email_address, required=True)
    parser.add_argument("--interactive", action="store_true")
    args = parser.parse_args()
    provision(args.directory, args.domain, args.operator, interactive=args.interactive)


if __name__ == "__main__":
    main()
