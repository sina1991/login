"""Create an ordinary 30nA Keycloak user through the local admin API."""
import argparse
import getpass
import http.client
import json
import os
import re
from pathlib import Path
import secrets
import stat
import sys
from urllib.parse import urlencode

from bootstrap import email_address
from gateway import hostname, LOGIN_CLIENT_ID, LOGIN_PATH, LOGOUT_REDIRECT_ATTRIBUTE

PRIVATE = Path("/etc/30na-login/local")


def read_settings(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
            raise ValueError(f"Expected a private root-owned file: {path.name}")
        return dict(line.rstrip("\n").split("=", 1) for line in stream if line.strip())


def post(domain, path, body, content_type, token=None, method="POST"):
    headers = {"Host": domain, "X-Forwarded-Proto": "https", "Content-Type": content_type}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    conn = http.client.HTTPConnection("127.0.0.1", 4181, timeout=15)
    try:
        conn.request(method, path, body.encode(), headers)
        response = conn.getresponse()
        return response.status, response.read(65536)
    finally:
        conn.close()


def access_token(domain, admin):
    form = urlencode({"grant_type": "password", "client_id": "admin-cli",
                      "username": admin["KC_BOOTSTRAP_ADMIN_USERNAME"],
                      "password": admin["KC_BOOTSTRAP_ADMIN_PASSWORD"]})
    status, body = post(domain, "/id/realms/master/protocol/openid-connect/token",
                        form, "application/x-www-form-urlencoded")
    if status != 200:
        raise ValueError(f"Local Keycloak admin authentication failed (HTTP {status}).")
    return json.loads(body)["access_token"]


def create_user(domain, admin, email, password, *, username=None):
    token = access_token(domain, admin)
    user = {"username": username or email, "email": email,
            "firstName": username or email.partition("@")[0], "lastName": "30nA",
            "enabled": True, "emailVerified": True,
            "credentials": [{"type": "password", "value": password, "temporary": True}],
            "requiredActions": ["UPDATE_PASSWORD"]}
    status, _ = post(domain, "/id/admin/realms/30na/users", json.dumps(user),
                     "application/json", token)
    if status == 409:
        raise ValueError("A user with this email already exists.")
    if status != 201:
        raise ValueError(f"Local Keycloak user creation failed (HTTP {status}).")


def main():
    parser = argparse.ArgumentParser(description=__doc__, prog="mt5-login-adduser")
    parser.add_argument("email", type=email_address)
    parser.add_argument("--prompt-password", action="store_true", help="Enter a temporary password privately.")
    args = parser.parse_args()
    if os.geteuid() != 0 or not sys.stdin.isatty() or not sys.stdout.isatty():
        parser.exit(2, "Run as root in a private interactive terminal.\n")
    try:
        if not (PRIVATE / "ready").is_file():
            raise ValueError("Shared Login installation is incomplete.")
        installation = read_settings(PRIVATE / "installation")
        domain = hostname(installation["domain"])
        allowed = read_settings(PRIVATE / "proxy.env")["OAUTH2_PROXY_EMAIL_DOMAINS"].lower()
        if args.email.rsplit("@", 1)[1].lower() != allowed:
            raise ValueError(f"This installation requires an email under {allowed}.")
        if input(f"Confirm you verified ownership of {args.email} [y/N]: ").lower() != "y":
            parser.exit(2, "Canceled.\n")
        if args.prompt_password:
            password = getpass.getpass("Temporary password: ")
            if not password or password != getpass.getpass("Repeat temporary password: "):
                raise ValueError("Passwords are empty or do not match.")
        else:
            password = secrets.token_urlsafe(27)
        create_user(domain, read_settings(PRIVATE / "keycloak.env"), args.email, password)
    except (OSError, KeyError, ValueError, http.client.HTTPException):
        # Report controlled errors only. Never dump a server response or secret.
        error = sys.exc_info()[1]
        if type(error) is ValueError:
            parser.exit(1, f"{error}\n")
        parser.exit(1, "Could not create user. Check the local Keycloak service and administrator configuration.\n")
    print(f"User created: {args.email}")
    if not args.prompt_password:
        print(f"Temporary password: {password}")
    print(f"Sign in and change the temporary password at https://{domain}/projects/")


def manage(domain, method, suffix="", data=None, *, token=None):
    """Fixed local realm. Callers supply a validated user ID or query."""
    if token is None:
        token = access_token(domain, read_settings(PRIVATE / "keycloak.env"))
    status, body = post(domain, "/id/admin/realms/30na/users" + suffix,
                        json.dumps(data) if data is not None else "", "application/json", token, method)
    if status not in (200, 204):
        raise ValueError("Keycloak operation failed.")
    return json.loads(body) if body else None


def lookup(domain, email):
    users = manage(domain, "GET", "?" + urlencode({"email": email, "exact": "true"}))
    if len(users) != 1 or users[0]["email"].lower() != email.lower():
        raise ValueError("Expected one matching user.")
    return users[0]


def list_user_emails(domain, allowed):
    token = access_token(domain, read_settings(PRIVATE / "keycloak.env"))
    emails = set()
    first = 0
    page_size = 50
    while True:
        query = urlencode({"first": first, "max": page_size, "briefRepresentation": "true"})
        users = manage(domain, "GET", "?" + query, token=token)
        for user in users:
            email = (user.get("email") or "").lower()
            if email.rpartition("@")[2] == allowed:
                emails.add(email)
        if len(users) < page_size:
            return sorted(emails)
        first += len(users)


def configure_logout_return():
    """Add the local login URL to the existing realm client's redirect allowlist."""
    domain = hostname(read_settings(PRIVATE / "installation")["domain"])
    redirect = f"https://{domain}{LOGIN_PATH}"
    token = access_token(domain, read_settings(PRIVATE / "keycloak.env"))
    clients_path = "/id/admin/realms/30na/clients"
    query = urlencode({"clientId": LOGIN_CLIENT_ID})
    status, body = post(domain, f"{clients_path}?{query}", "", "application/json", token, "GET")
    if status != 200:
        raise ValueError(f"Unable to read the Login client (HTTP {status}).")
    clients = json.loads(body)
    if len(clients) != 1 or clients[0]["clientId"] != LOGIN_CLIENT_ID:
        raise ValueError("Expected one matching Login client.")
    client_id = clients[0]["id"]
    if not re.fullmatch(r"[a-zA-Z0-9-]+", client_id):
        raise ValueError("Invalid Login client ID.")
    client_path = f"{clients_path}/{client_id}"
    status, body = post(domain, client_path, "", "application/json", token, "GET")
    if status != 200:
        raise ValueError(f"Unable to read Login client settings (HTTP {status}).")
    client = json.loads(body)
    if client["clientId"] != LOGIN_CLIENT_ID:
        raise ValueError("Unexpected Login client.")
    attributes = client.get("attributes") or {}
    redirects = [entry for entry in attributes.get(LOGOUT_REDIRECT_ATTRIBUTE, "").split("##") if entry]
    if redirect in redirects:
        return
    attributes[LOGOUT_REDIRECT_ATTRIBUTE] = "##".join([*redirects, redirect])
    status, _ = post(domain, client_path, json.dumps({"attributes": attributes}),
                     "application/json", token, "PUT")
    if status != 204:
        raise ValueError(f"Unable to set the logout return URL (HTTP {status}).")


if __name__ == "__main__":
    main()
