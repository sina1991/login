"""Add the paper slot to a running gateway without regenerating existing routes."""
import argparse
from html import escape
from pathlib import Path
import re
import subprocess
import time
from tempfile import NamedTemporaryFile

from gateway import HPRTEST_ROUTES, hostname

PROJECT = "hpr-eurusd-test"
TITLE = "HPR Test EURUSD"
PORT = 8779
MARKER = "# HPR Test EURUSD paper slot"


def add_route(config, domain):
    anchor = re.compile(r"(?m)^[ \t]*location = /projects/ \{")
    matches = list(anchor.finditer(config))
    if len(matches) != 1 or f"server_name {domain};" not in config:
        raise ValueError("Could not locate the existing Projects gateway.")
    route = f"    {MARKER}\n" + HPRTEST_ROUTES.replace("hprtest", PROJECT).replace("8767", str(PORT))
    if route in config:
        return config
    if PROJECT in config:
        raise ValueError("An existing EURUSD test route needs review.")
    index = matches[0].start()
    return config[:index] + route + config[index:]


def add_link(portal, url):
    if url in portal or f'href="/{PROJECT}/"' in portal:
        return portal
    links = list(re.finditer(r"</ul\s*>", portal, flags=re.IGNORECASE))
    if len(links) != 1:
        raise ValueError("Could not locate the existing project list.")
    index = links[0].start()
    return portal[:index] + f'<li><a href="{escape(url, quote=True)}">{TITLE}</a></li>' + portal[index:]


def atomic_write(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
    try:
        temp.write_bytes(data)
        temp.chmod(path.stat().st_mode & 0o777)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def check_status(url, expected, *options):
    status = subprocess.check_output(
        ["curl", "-sS", "--max-time", "8", "-o", "/dev/null", "-w", "%{http_code}", *options, url],
        text=True,
    )
    if status != expected:
        raise RuntimeError(f"Unexpected HTTP status {status} for {url}, expected {expected}.")


def check_reloaded_routes(url, options):
    deadline = time.monotonic() + 15
    while True:
        try:
            check_status(url, "302", *options)
            check_status(url + "paper-chain/result", "401", *options)
            return
        except (RuntimeError, subprocess.CalledProcessError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.5)


def register(domain, site, portal, registry):
    url = f"https://{domain}/{PROJECT}/"
    original_config = site.read_bytes()
    original_portal = portal.read_bytes()
    updated_config = add_route(original_config.decode(), domain).encode()
    updated_portal = add_link(original_portal.decode(), url).encode()
    local_tls = ("--resolve", f"{domain}:443:127.0.0.1")
    check_status(f"http://127.0.0.1:{PORT}/research/status", "200")
    check_status(f"http://127.0.0.1:{PORT}/paper-chain/result", "401")
    check_status(f"https://{domain}/projects/", "302", *local_tls)
    subprocess.run(["nginx", "-t"], check=True)
    changed_config = updated_config != original_config
    changed_portal = updated_portal != original_portal
    try:
        if changed_config:
            atomic_write(site, updated_config)
            subprocess.run(["nginx", "-t"], check=True)
            subprocess.run(["systemctl", "reload", "nginx"], check=True)
        check_reloaded_routes(url, local_tls)
        if changed_portal:
            atomic_write(portal, updated_portal)
        subprocess.run(["python3", str(Path(__file__).with_name("registry.py")), "--db",
                        str(registry), "register", PROJECT, TITLE, url], check=True)
    except Exception:
        if changed_portal:
            atomic_write(portal, original_portal)
        if changed_config:
            atomic_write(site, original_config)
            subprocess.run(["nginx", "-t"], check=True)
            subprocess.run(["systemctl", "reload", "nginx"], check=True)
        raise
    print(f"Registered {TITLE} at {url}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("domain", type=hostname)
    parser.add_argument("site", type=Path)
    parser.add_argument("portal", type=Path)
    parser.add_argument("registry", type=Path)
    args = parser.parse_args()
    register(args.domain, args.site, args.portal, args.registry)
