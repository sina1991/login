"""Install or remove the isolated Linux-MT5 27-13 Projects slot."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import time
from tempfile import TemporaryDirectory

from gateway import AUTH_PROXY, hostname
from register_eurusd_test import atomic_write, check_status
from registry import database

PROJECT = 'linux-mt5-preview-27-13'
TITLE = 'Linux-MT5 27-13 · Simulation'
WEB = Path('/var/lib/30na-login/web')
ASSETS = WEB.parent / PROJECT
SITE = Path('/etc/nginx/sites-available/30na-login-local')
DB = WEB.parent / 'projects.sqlite3'
ANCHOR = '    location = /projects/ {'
FILES = ('index.html', 'linux-mt5-preview-27-13.html',
         'slot-01/linux-mt5-preview-27-07.html')
PATHS = ('', *FILES[1:])


def routes(*, legacy=False):
    rules = []
    for path, filename in zip(PATHS, FILES):
        # Match the Projects gateway pattern for a URI ending in a slash.
        mapping = f'alias {ASSETS / filename};'
        if not path and not legacy:
            mapping = f'root {ASSETS};\n        try_files /index.html =404;'
        rules.append(f"""    location = /{PROJECT}/{path} {{
        auth_request /oauth2/auth;
        error_page 401 =302 /login/;
        limit_except GET {{ deny all; }}
        {mapping}
        default_type text/html;
        add_header Cache-Control "no-store" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header Content-Security-Policy "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'" always;
        add_header Referrer-Policy "no-referrer" always;
    }}
""")
    return ''.join(rules)


def patch(site, portal, domain, removing):
    route = routes()
    link = f'<li><a href="https://{domain}/{PROJECT}/">{TITLE}</a></li>'
    if removing:
        if routes(legacy=True) in site:
            route = routes(legacy=True)
        if site.count(route) != 1 or portal.count(link) != 1:
            raise ValueError('The installed preview route or card differs from this revision.')
        return site.replace(route, '', 1), portal.replace(link, '', 1)

    auth = re.findall(r'(?m)^    location = /oauth2/auth \{\n[\s\S]*?^    }', site)
    closing = list(re.finditer(r'</ul\s*>', portal, re.I))
    if (site.count(ANCHOR) != 1 or len(closing) != 1 or len(auth) != 1
            or f'proxy_pass {AUTH_PROXY};' not in auth[0]
            or 'proxy_set_header X-30NA-Route $request_uri;' not in auth[0]
            or f'server_name {domain};' not in site or PROJECT in site or PROJECT in portal):
        raise ValueError('Expected the current Projects gateway, permission check and a free slot.')
    index = closing[0].start()
    return (site.replace(ANCHOR, route + ANCHOR, 1),
            portal[:index] + link + portal[index:])


def reload_nginx():
    subprocess.run(['nginx', '-t'], check=True)
    subprocess.run(['systemctl', 'reload', 'nginx'], check=True)


def check_routes(domain, url):
    # Old Nginx workers can still accept requests briefly after reload.
    deadline = time.monotonic() + 15
    while True:
        try:
            for path in PATHS:
                check_status(url + path, '302', '--resolve', f'{domain}:443:127.0.0.1')
            return
        except (RuntimeError, subprocess.CalledProcessError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.5)


def repair(domain, url, source, site, portal):
    # Only migrate a complete slot installed by this exact installer.
    clean_site, clean_portal = patch(site, portal, domain, True)
    candidate, _ = patch(clean_site, clean_portal, domain, False)
    if ASSETS.is_symlink() or not ASSETS.is_dir():
        raise ValueError('Missing preview directory or unexpected symlink.')
    for filename in FILES:
        asset = ASSETS / filename
        if asset.is_symlink() or asset.read_bytes() != (source / filename).read_bytes():
            raise ValueError(f'Preview asset differs: {filename}')
    with database(DB) as db:
        rows = db.execute('SELECT project_id,title,url FROM projects WHERE project_id=? OR url=?',
                          (PROJECT, url)).fetchall()
        if [tuple(row) for row in rows] != [(PROJECT, TITLE, url)]:
            raise ValueError('Unexpected preview registry state.')
    if site != candidate:
        atomic_write(SITE, candidate.encode())
        try:
            reload_nginx()
            check_routes(domain, url)
        except Exception:
            atomic_write(SITE, site.encode())
            reload_nginx()
            raise
        print(f'Repaired {url}')
    else:
        check_routes(domain, url)
        print(f'Already installed {url}')


def apply(domain, source):
    removing = source is None
    portal = WEB / 'projects.html'
    url = f'https://{domain}/{PROJECT}/'
    original_site, original_portal = SITE.read_bytes(), portal.read_bytes()
    subprocess.run(['nginx', '-t'], check=True)
    if not removing and PROJECT in original_site.decode():
        return repair(domain, url, source, original_site.decode(), original_portal.decode())
    site, page = patch(original_site.decode(), original_portal.decode(), domain, removing)
    if removing:
        if not ASSETS.is_dir() or ASSETS.is_symlink():
            raise ValueError('Installed preview directory missing.')
    elif ASSETS.exists() or ASSETS.is_symlink():
        raise ValueError('Preview asset destination already exists.')

    with TemporaryDirectory(prefix='.mt5-preview-', dir=WEB.parent) as temp:
        staged = Path(temp) / PROJECT
        published = False
        site_changed = False
        portal_changed = False
        try:
            if not removing:
                staged.mkdir(mode=0o755)
                staged.chmod(0o755)
                for filename in FILES:
                    dest = staged / filename
                    dest.parent.mkdir(mode=0o755, exist_ok=True)
                    dest.parent.chmod(0o755)
                    shutil.copyfile(source / filename, dest)
                    dest.chmod(0o644)
                staged.rename(ASSETS)
                published = True
            with database(DB) as db:
                rows = db.execute('SELECT project_id,title,url FROM projects WHERE project_id=? OR url=?',
                                  (PROJECT, url)).fetchall()
                expected = [(PROJECT, TITLE, url)] if removing else []
                if [tuple(row) for row in rows] != expected:
                    raise ValueError('Preview registry state conflicts with the requested action.')
                if removing:
                    db.execute('DELETE FROM projects WHERE project_id=?', (PROJECT,))
                else:
                    db.execute('INSERT INTO projects VALUES (?, ?, ?)', (PROJECT, TITLE, url))
                atomic_write(SITE, site.encode())
                site_changed = True
                reload_nginx()
                if not removing:
                    check_routes(domain, url)
                atomic_write(portal, page.encode())
                portal_changed = True
                if removing:
                    ASSETS.rename(staged)
        except Exception:
            if removing and staged.exists():
                staged.rename(ASSETS)
            if portal_changed:
                atomic_write(portal, original_portal)
            if site_changed:
                atomic_write(SITE, original_site)
                reload_nginx()
            if published:
                ASSETS.rename(staged)
            raise
    print(f'{"Removed" if removing else "Installed"} {url}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('domain', type=hostname)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--install-from', type=Path)
    action.add_argument('--remove', action='store_true')
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.exit(1, 'Run on the Shared Login host as root.\n')
    with open('/run/lock/30na-login-install.lock', 'a', encoding='utf-8') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            apply(args.domain, args.install_from)
        except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as error:
            parser.exit(1, f'Preview slot: {error}\n')


if __name__ == '__main__':
    main()
