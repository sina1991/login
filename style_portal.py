"""Install or remove the Old Style UI Light stylesheet on an existing gateway."""
import argparse
import fcntl
import os
from pathlib import Path
import subprocess

from gateway import KEYCLOAK_ROUTES, hostname
from register_eurusd_test import atomic_write, check_status

SITE = Path('/etc/nginx/sites-available/30na-login-local')
WEB = Path('/var/lib/30na-login/web')
ASSET = WEB / '30na-old-light-v1.css'
LINK = '<link rel="stylesheet" href="/30na-old-light-v1.css">'
PROJECTS = '    location = /projects/ {'
LOGIN = '    location ^~ /id/realms/30na/ {'
STATIC = """    location = /30na-old-light-v1.css {
        root /var/lib/30na-login/web;
        default_type text/css;
        add_header Cache-Control "no-cache";
        add_header X-Content-Type-Options nosniff;
    }
"""


def transform(site, domain, remove):
    if (site.count(PROJECTS) != 1 or site.count(LOGIN) != 1
            or site.count(f'server_name {domain};') != 1
            or 'try_files /projects.html =404;' not in site):
        raise ValueError('Expected one standard local Projects and Keycloak gateway.')
    # The login screen keeps its original form, actions, CSP and session cookies.
    login = LOGIN + f"\n        sub_filter '</head>' '{LINK}</head>';"
    projects = STATIC + PROJECTS + f"\n        sub_filter '</title>' '</title>{LINK}';"
    if remove:
        if site.count(login) != 1 or site.count(projects) != 1:
            raise ValueError('Unrecognized style installation.')
        return site.replace(login, LOGIN).replace(projects, PROJECTS)
    if ASSET.name in site or KEYCLOAK_ROUTES.strip() not in site:
        raise ValueError('Conflicting stylesheet or custom Keycloak gateway.')
    return site.replace(LOGIN, login).replace(PROJECTS, projects)


def reload_site():
    subprocess.run(['nginx', '-t'], check=True)
    subprocess.run(['systemctl', 'reload', 'nginx'], check=True)


def apply(domain, remove):
    original = SITE.read_bytes()
    css = Path(__file__).with_name('oldstyle.css').read_bytes()
    if ASSET.is_symlink() or SITE.is_symlink():
        raise ValueError('Unexpected symbolic link.')
    if ASSET.exists() and ASSET.read_bytes() != css:
        raise ValueError('Existing CSS differs from the selected revision.')
    if not remove and ASSET.exists():
        transform(original.decode(), domain, True)
        print('Old Style UI Light already installed.')
        return
    updated = transform(original.decode(), domain, remove)
    subprocess.run(['nginx', '-t'], check=True)
    try:
        if not remove:
            with ASSET.open('xb') as output:
                output.write(css)
            ASSET.chmod(0o644)
        atomic_write(SITE, updated.encode())
        reload_site()
        if remove:
            ASSET.unlink(missing_ok=True)
        else:
            subprocess.run(['curl', '--fail', '--silent', '--show-error', '--retry', '4',
                            '--retry-all-errors', '--max-time', '5', '--resolve', f'{domain}:443:127.0.0.1',
                            f'https://{domain}/{ASSET.name}', '-o', '/dev/null'], check=True)
            check_status(f'https://{domain}/projects/', '302', '--resolve', f'{domain}:443:127.0.0.1')
    except Exception:
        atomic_write(SITE, original)
        reload_site()
        if not remove:
            ASSET.unlink(missing_ok=True)
        raise
    print('Old Style UI Light removed.' if remove else 'Old Style UI Light installed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('domain', type=hostname)
    parser.add_argument('--remove', action='store_true')
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.exit(1, 'Run as root.\n')
    with open('/run/lock/30na-login-install.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        apply(args.domain, args.remove)
