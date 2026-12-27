"""Private, resumable first installation for Ubuntu 24.04."""
import fcntl
import getpass
import hashlib
import argparse
import os
from pathlib import Path
import pwd
import re
import secrets
import subprocess
import sys
import tempfile
import time

from gateway import hostname, catalog
from user_admin import PRIVATE, create_user, lookup, read_settings

ROOT = Path(__file__).resolve().parent
USER = "mt5-linux"
STATE = Path("/var/lib/30na-user-management")
FRESH = Path("/var/lib/linux-mt5-fresh")
OWNER = Path("/etc/30na-login/mt5-owner.env")
MARKER = Path("/etc/30na-mt5-linux")
REVISION = "a6f9e71af14f180d65c3eda0784f8c31a38dba9b"
INSTALLER_DIGEST = "cc57441aa8aedd80665debccfaa7cb5fad91561040c975f0e229c5f7385033de"
SLOTS = "/usr/local/sbin/mt5-login-slots"


def write_atomic(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as handle:
        handle.write(value + "\n")
    os.replace(handle.name, path)


def linux_account(password):
    try:
        account = pwd.getpwnam(USER)
    except KeyError:
        if Path("/home/mt5-linux").exists():
            raise SystemExit("Existing home requires review.")
        subprocess.run(["useradd", "-m", "-U", "-s", "/bin/bash", USER], check=True)
        subprocess.run(["chpasswd"], input=f"{USER}:{password}\n", text=True, check=True)
        return
    if account.pw_uid < 1000 or account.pw_dir != "/home/mt5-linux":
        raise SystemExit("Unexpected Linux account. Review before retry.")
    # Ubuntu 24.04 ships Python 3.12 and libcrypt with yescrypt support.
    import crypt
    import spwd
    stored = spwd.getspnam(USER).sp_pwdp
    if stored.startswith(("!", "*")) or not secrets.compare_digest(crypt.crypt(password, stored) or "", stored):
        raise SystemExit("Linux account verification failed.")


def gateway(domain, email):
    subprocess.run(["bash", str(ROOT / "install.sh"), domain, "", email],
                   env=dict(os.environ, LOGIN_INTERACTIVE="1"), check=True)


def installation_domain(domain):
    if domain is not None:
        return hostname(domain.strip().lower().removesuffix("."))
    while True:
        value = input("Server domain (without https://): ").strip().lower().removesuffix(".")
        try:
            return hostname(value)
        except argparse.ArgumentTypeError:
            print("Enter only a DNS hostname, for example x.30na.top.", file=sys.stderr)


def setup(domain=None):
    if PRIVATE.exists() and not (PRIVATE / "interactive").is_file():
        raise SystemExit("Existing standalone Login detected. Use the existing installation guide.")
    if not MARKER.exists() and (FRESH.exists() or Path("/etc/linux-mt5").exists()):
        raise SystemExit("Existing MT5 installation requires coordinated review.")
    if (PRIVATE / "owner-created").exists():
        settings = read_settings(PRIVATE / "installation")
        if domain is not None and installation_domain(domain) != settings["domain"]:
            raise SystemExit("Existing installation uses a different domain.")
        domain = settings["domain"]
    else:
        domain = installation_domain(domain)
        email = f"{USER}@{domain}"
        if PRIVATE.exists() and read_settings(PRIVATE / "installation") != {"domain": domain, "operator": email}:
            raise SystemExit("Existing domain or owner differs.")
        password = getpass.getpass(f"Linux password for {USER} (also temporary for Shared Login): ")
        if not password or any(c in password for c in "\r\n\x00"):
            raise SystemExit("Invalid password.")
        linux_account(password)
        if not (PRIVATE / "ready").exists():
            gateway(domain, email)
        else:
            subprocess.run(["bash", str(ROOT / "scripts/install-admin-tools.sh")], check=True)
        admin = read_settings(PRIVATE / "keycloak.env")
        try:
            create_user(domain, admin, email, password, username=USER)
        except ValueError as error:
            if "already exists" not in str(error):
                raise
            existing = lookup(domain, email)
            if existing["username"] != USER or not existing["enabled"]:
                raise SystemExit("Owner conflict.")
        del password
        write_atomic(PRIVATE / "owner-created", USER)
    if not (PRIVATE / "browser-verified").exists():
        if OWNER.is_symlink():
            raise SystemExit("Unsafe owner configuration.")
        STATE.mkdir(mode=0o700, exist_ok=True)
        challenge = secrets.token_hex(24)
        write_atomic(STATE / "pending", challenge)
        print(f"Open https://{domain}/projects/ as {USER}. Change the temporary password.")
        print("Open User Management and click Confirm installation. Waiting up to 15 minutes.", flush=True)
        for _ in range(900):
            evidence = STATE / "approval"
            if evidence.exists():
                nonce, _, subject = evidence.read_text().strip().partition(" ")
                if nonce == challenge and re.fullmatch(r"[A-Za-z0-9._@:+-]+", subject):
                    if OWNER.exists() and read_settings(OWNER) != {"MT5_LOGIN_SUBJECT": subject}:
                        raise SystemExit("Owner configuration mismatch.")
                    write_atomic(OWNER, "MT5_LOGIN_SUBJECT=" + subject)
                    write_atomic(PRIVATE / "browser-verified", USER)
                    (STATE / "pending").unlink(missing_ok=True)
                    evidence.unlink(missing_ok=True)
                    break
            time.sleep(1)
        else:
            raise SystemExit("Browser approval pending. Rerun --interactive to continue.")
    if not MARKER.exists():
        write_atomic(MARKER, USER)
        MARKER.chmod(0o644)
    print("Shared Login verified. User Management installed.")


def runtime_ready():
    return (all((FRESH / name).is_file() and (FRESH / name).read_text().strip() == REVISION
                for name in ("sha", "complete"))
            and os.access("/home/mt5-linux/.local/bin/mt5-dashboard", os.X_OK))


def install_runtime():
    print("Prepare PROP and PERSONAL. Enter name, server, login and Master password in each Nano form.", flush=True)
    with tempfile.TemporaryDirectory() as work:
        script = Path(work) / "install.sh"
        subprocess.run(["curl", "-q", "-fsSL", "--proto", "=https",
                        f"https://raw.githubusercontent.com/sina1991/linux-mt5/{REVISION}/install.sh",
                        "-o", script], check=True)
        if hashlib.sha256(script.read_bytes()).hexdigest() != INSTALLER_DIGEST:
            raise SystemExit("Unexpected MT5 installer digest.")
        subprocess.run(["bash", script, "--fresh", REVISION], check=True)
    if not runtime_ready():
        raise SystemExit("Both account verifications must finish before continuing.")


def dashboard_installed():
    unit = Path("/etc/systemd/system/linux-mt5-dashboard.socket")
    registration = any(key == "linux-mt5" for key, _, _ in
                       catalog(Path("/var/lib/30na-login/projects.sqlite3")))
    if unit.exists() != registration:
        raise SystemExit("Dashboard registration incomplete. Inspect the slot backup before retrying.")
    if registration and subprocess.run(["systemctl", "is-active", "--quiet", unit.name]).returncode:
        raise SystemExit("Registered dashboard socket is inactive.")
    return registration


def menu():
    while True:
        ready = runtime_ready()
        dashboard = dashboard_installed()
        print("User Management: installed")
        print("1. Linux-MT5:", "installed" if ready else "ready to install or resume")
        print("2. mt5dashboard:", "installed" if dashboard else
              "ready" if ready else "requires Linux-MT5")
        choice = input("A. Install All | 1 or 2. Install one | Enter. Finish: ").strip().lower()
        if not choice:
            return
        if choice not in ("a", "1", "2"):
            continue
        if choice in ("a", "1") and not ready:
            install_runtime()
        if choice in ("a", "2") and not dashboard:
            if not runtime_ready():
                print("Install Linux-MT5 first. Both accounts must be verified.")
                continue
            subprocess.run([SLOTS, "mt5dashboard"], check=True)


def main():
    if os.geteuid() or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit("Use a private interactive root terminal.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("domain", nargs="?", help="DNS hostname for this server.")
    args = parser.parse_args()
    os.umask(0o077)
    with open("/run/lock/30na-interactive.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        setup(args.domain)
        menu()


if __name__ == "__main__":
    try:
        main()
    except argparse.ArgumentTypeError as exc:
        sys.exit(f"Invalid server domain. {exc} Enter only a hostname, for example x.30na.top.")
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Installation stopped ({type(exc).__name__}). Check the last stage before retrying.")
