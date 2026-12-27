"""Reversible 27-11 portal and dashboard overlay. Run as owner; never launches an engine."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import socket

from gateway import AUTH_PROXY, MT5_BINDING, USER_MANAGEMENT_LINK, hostname
from install_mt5_preview import PROJECT, ASSETS, WEB, SITE, routes, reload_nginx
from register_eurusd_test import atomic_write, check_status
import style_portal

HERE = Path(__file__).resolve().parent
TARGET = 'bf9ae5d5175b342d70dd56068784b52b014f21f6'
BASE = '6c5d27dd2539270dd67637761840df196362bb4c'
ROOT = WEB.parent / 'temp-27-11'
APP = Path('/opt/linux-mt5/temp-27-11')
SERVICE = 'linux-mt5-dashboard.service'
DROP = Path('/etc/systemd/system') / (SERVICE+'.d') / '27-11.conf'
SOCK = DROP.parent.parent/'mt5-temp-2711.socket'
HANDLER = DROP.parent.parent/'mt5-temp-2711@.service'
PRIVATE = Path('/run/mt5-temp-2711/private.sock')
MOUNT = Path('/run/mt5-catalogue-2711.sock')
BOOK = Path('/etc/linux-mt5/account-book')
ADAPTER = Path('/usr/local/libexec/linux-mt5-accounts/catalogue_v2.py')
STATE = Path('/var/lib/30na-login/.temp-27-11')
PROFILE = 'linux-mt5-preview-27-13.html'


def need(value, reason):
    if not value:
        raise ValueError(reason)


def once(text, key, value):
    need(text.count(key) == 1, 'Missing or ambiguous gateway anchor: '+key[:54])
    return text.replace(key, value, 1)


def home(portal, domain, accepted):
    links = re.findall(r'<ul>(.*?)</ul>', portal, re.S)
    need(len(links) == 1 and '/logout/' in portal, 'Unrecognized project inventory')
    links = once(links[0], USER_MANAGEMENT_LINK, '')
    for name in (PROJECT, 'linux-mt5'):
        path = re.escape(f'https://{domain}/{name}/')
        item = re.findall(r'<li><a href="'+path+r'">[^<]+</a></li>', links)
        need(len(item) == 1, 'Project link mismatch: '+name)
        if name == PROJECT or accepted:
            links = once(links, item[0], '')
    return once((HERE/'projects-27-11.html').read_text(), '<!--OTHER-->', links)


def shell(src):
    html = (src/'src/linux_mt5/dashboard/assets/index.html').read_text()
    for name in ('app.css','light.css','themes.css','app.js'):
        html = once(html, '="'+name+'"', '="/linux-mt5/'+name+'"')
    return html


def gateway(site, domain, owner):
    prefix, tls = style_portal.split_gateway(site, domain)
    return prefix + gateway_tls(tls, domain, owner)


def gateway_tls(site, domain, owner):
    need(site.count(f'server_name {domain};') == 1 and f'proxy_pass {AUTH_PROXY};' in site
         and 'proxy_set_header X-30NA-Route $request_uri;' in site
         and 'location = /user-management/ {' in site, 'Existing authenticated local portal required')
    old = routes()
    new = once(old, f'root {ASSETS};', f'root {ROOT};')
    new = once(new, f'alias {ASSETS/PROFILE};', f'alias {ROOT/PROFILE};')
    # Only the connected profile page may fetch authenticated same-origin assets and JSON.
    head, tail = new.split(f'alias {ROOT/PROFILE};')
    tail = tail.replace("script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'",
                        "script-src 'self'; style-src 'self'; img-src data:; connect-src 'self'", 1)
    need("connect-src 'self'" in tail.split('    }',1)[0], 'Profile CSP unavailable')
    site = once(site, old, head+f'alias {ROOT/PROFILE};'+tail)
    prefix, section = site.split('    location = /projects/ {')
    location, rest = section.split('    }',1)
    need('auth_request /oauth2/auth;' in location and 'try_files /projects.html =404;' in location,
         'Protected Projects required')
    location = once(location, f'root {WEB};', f'root {ROOT};')
    site = prefix+'    location = /projects/ {'+location+'    }'+rest
    if not owner:
        return site
    need('location = /linux-mt5/api/accounts' not in site and MT5_BINDING in site,
         'Review existing dashboard management gateway')
    anchor = '    location ^~ /linux-mt5/ {'
    general = site.split(anchor)[1].split('    }',1)[0]
    need('proxy_pass_request_headers off;' in general and 'auth_request /oauth2/auth;' in general
         and 'limit_except GET { deny all; }' in general, 'Unrecognized read-only gateway')
    site = once(site, MT5_BINDING, MT5_BINDING+'\n        auth_request_set $temp_actor $upstream_http_x_auth_request_user;')
    hdr = 'proxy_set_header X-MT5-Subject $mt5_subject;'
    site = once(site, hdr, hdr+'\n        proxy_set_header X-MT5-Actor $temp_actor;')
    return once(site, anchor, """    location = /linux-mt5/api/accounts {
        auth_request /oauth2/auth;
        error_page 401 =302 /login/;
        auth_request_set $temp_binding $upstream_http_x_30na_dashboard_binding;
        auth_request_set $temp_user $upstream_http_x_auth_request_user;
        limit_except GET POST { deny all; }
        client_max_body_size 16k;
        client_body_buffer_size 32k;
        proxy_pass_request_headers off;
        proxy_set_header Host localhost;
        proxy_set_header X-MT5-Subject $temp_binding;
        proxy_set_header X-MT5-Actor $temp_user;
        proxy_set_header Origin $http_origin;
        proxy_set_header Sec-Fetch-Site $http_sec_fetch_site;
        proxy_set_header Content-Type $content_type;
        proxy_pass http://unix:/run/linux-mt5-dashboard.sock:/api/accounts;
    }
"""+anchor)


def unit(domain, owner):
    text = f"""[Service]
ExecStart=
ExecStart=/usr/bin/python3 -I -B {APP}/mt5-dashboard --shared-login"""
    if not owner:
        return text+'\n'
    # The sudo rule and extended dispatcher exist only inside this service's mount namespace.
    return text+f""" --manage-accounts
Environment=MT5_DASHBOARD_ORIGIN=https://{domain}
Environment=MT5_PRIVATE_CATALOGUE=1
BindReadOnlyPaths={PRIVATE}:{MOUNT}
[Unit]
Requires={SOCK.name}
After={SOCK.name}
"""


def units(user):
    return {SOCK:f"""[Socket]
ListenStream={PRIVATE}
SocketUser={user}
SocketMode=0600
DirectoryMode=0700
Accept=yes
MaxConnections=8
RemoveOnStop=yes
""".encode(),HANDLER:f"""[Service]
ExecStart=/usr/local/sbin/mt5-account --machine catalogue-v2
StandardInput=socket
StandardOutput=socket
StandardError=null
UMask=0077
RuntimeMaxSec=25
LimitCORE=0
Environment=PYTHONDONTWRITEBYTECODE=1
TemporaryFileSystem=/usr/local/libexec/linux-mt5-accounts/__pycache__:mode=0700
BindReadOnlyPaths={APP}/catalogue_v2.py:{ADAPTER}
""".encode()}


def run(*cmd):
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)


def write(path, data, mode=0o644):
    with path.open('xb') as f:
        f.write(data)
        os.fchmod(f.fileno(),mode)


def trusted(path):
    for p in (path,*path.parents):
        need(not p.is_symlink() and p.stat().st_uid == 0 and not p.stat().st_mode & 0o022,
             'Untrusted path: '+str(p))


def probe(domain):
    option = ('--resolve',f'{domain}:443:127.0.0.1')
    check_status('https://'+domain+'/login/','302',*option)
    check_status('https://'+domain+'/'+style_portal.ASSET.name,'200',*option)
    for route in ('projects/', PROJECT+'/', PROJECT+'/'+PROFILE+'?profile=blue',
                  PROJECT+'/'+PROFILE+'?profile=yellow', 'linux-mt5/api/status',
                  'linux-mt5/api/accounts','user-management/'):
        check_status('https://'+domain+'/'+route,'302',*option)
    print('Anonymous redirects PASS · authenticated review still required')


def service():
    run('systemctl','daemon-reload')
    run('systemctl','restart',SERVICE)
    for name in (SERVICE,'linux-mt5-dashboard.socket'):
        run('systemctl','is-active','--quiet',name)
    check_status('http://localhost/','403','--noproxy','*','--unix-socket','/run/linux-mt5-dashboard.sock')
    if DROP.exists() and SOCK.exists():
        pid = subprocess.check_output(['systemctl','show',SERVICE,'-p','MainPID','--value'],text=True).strip()
        need(pid.isdigit() and int(pid)>1,'Dashboard process unavailable')
        proc = Path('/proc')/pid
        need(re.search(r'^NoNewPrivs:\s+1$',(proc/'status').read_text(),re.M),'Dashboard sandbox changed')
        trusted(PRIVATE.parent)
        need(PRIVATE.parent.stat().st_mode & 0o777==0o700 and
             (proc/'root'/MOUNT.relative_to('/')).samefile(PRIVATE), 'Private mount unavailable')
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as peer:
            peer.settimeout(15)
            peer.connect(str(PRIVATE))
            peer.sendall(b'{"action":"list"}')
            peer.shutdown(socket.SHUT_WR)
            with peer.makefile('rb') as reply:
                data = json.loads(reply.read(4194305))
            need('accounts' in data and 'slots' in data,'Catalogue unavailable')
        print('Private catalogue list PASS')


def idle():
    need(not json.loads(subprocess.check_output(['/usr/local/sbin/mt5-account','--machine','engine','status']))['runs'],
         'Execution record present; review before switching')


def restore():
    trusted(STATE)
    need(SITE.read_bytes() in ((STATE/'before').read_bytes(),(STATE/'after').read_bytes()),
         'Gateway changed since install; review before restore')
    for path, saved in ((DROP,'unit'),(SOCK,SOCK.name),(HANDLER,HANDLER.name)):
        if path.exists():
            need(not path.is_symlink() and (STATE/saved).exists() and path.read_bytes()==(STATE/saved).read_bytes(),
                 'Unexpected override: '+str(path))
    skin = style_portal.ASSET
    old = (STATE/'skin').read_bytes() if (STATE/'skin').exists() else None
    need(not skin.is_symlink() and (skin.read_bytes() if skin.exists() else None) in
         (old,(HERE/'oldstyle.css').read_bytes()), 'Login CSS changed since install')
    if old is not None:
        atomic_write(skin,old)
    atomic_write(SITE,(STATE/'before').read_bytes())
    reload_nginx()
    if old is None:
        skin.unlink(missing_ok=True)
    if DROP.exists():
        DROP.unlink()
        service()
    if SOCK.exists():
        run('systemctl','stop',SOCK.name)
    for path in (SOCK,HANDLER):
        path.unlink(missing_ok=True)
    run('systemctl','daemon-reload')
    if (STATE/SOCK.name).exists() and PRIVATE.parent.exists():
        PRIVATE.parent.rmdir()
    if (STATE/SOCK.name).exists() and MOUNT.exists():
        trusted(MOUNT)
        need(MOUNT.is_file() and MOUNT.stat().st_size==0,'Unexpected mount point')
        MOUNT.unlink()
    for folder in (ROOT,APP,STATE):
        if folder.exists():
            shutil.rmtree(folder)
    print('Original login, portal and dashboard restored.')


def install(domain, src, sha, owner, plan):
    need(sha == TARGET and src == Path('/opt/linux-mt5/review-'+sha),'Expected pinned review path')
    trusted(src)
    need(subprocess.check_output(['git','-C',src,'rev-parse','HEAD'],text=True).strip()==sha
         and not subprocess.check_output(['git','-C',src,'status','--porcelain','--ignored']), 'Dirty/wrong checkout')
    for p in (ROOT,APP,STATE,DROP,SOCK,HANDLER,PRIVATE.parent,MOUNT):
        need(not os.path.lexists(p),'Already present: '+str(p))
    trusted(SITE)
    trusted(APP.parent)
    trusted(HERE)
    trusted(WEB.parent)
    trusted(DROP.parent.parent)
    if DROP.parent.exists():
        trusted(DROP.parent)
    trusted(WEB/'projects.html')
    need(not subprocess.check_output(['systemctl','show',SERVICE,'-p','DropInPaths','--value'],text=True).strip(),
         'Review existing dashboard overrides first')
    base = Path('/var/lib/linux-mt5-deployment/runs')/BASE
    journal = json.loads((base/'journal.json').read_text())
    need(journal['source_sha']==BASE and len(journal['steps'])==9 and not journal['inflight']
         and not journal.get('rolled_back'),'Expected completed 27-14 deployment')
    user = 'mt5-linux' if Path('/etc/30na-mt5-linux').is_file() else 'linux-mt5'
    need(subprocess.check_output(['systemctl','show',SERVICE,'-p','User','--value'],text=True).strip()==user,
         'Unexpected dashboard user')
    run('runuser','-u',user,'--','test','-x',APP.parent)
    installed = Path('/home')/user/'.local/opt/linux-mt5/current'
    original = Path('/opt/linux-mt5/review-'+BASE)
    trusted(original)
    need(subprocess.check_output(['git','-C',original,'rev-parse','HEAD'],text=True).strip()==BASE
         and not subprocess.check_output(['git','-C',original,'status','--porcelain']), 'Baseline checkout changed')
    for path in ('mt5-dashboard','src/linux_mt5/dashboard/assets/app.js','src/linux_mt5/dashboard/api.py'):
        need((installed/path).read_bytes()==(original/path).read_bytes(), 'Active version mismatch')
    if owner:
        for folder,mode in ((BOOK,0o700),(Path('/run/linux-mt5-account-admin'),0o700),
                            (Path('/run/linux-mt5-profile-control'),0o755)):
            trusted(folder)
            need(folder.is_dir() and folder.stat().st_mode & 0o777==mode, 'Unexpected control directory')
        trusted(ADAPTER)
        need(not any(SOCK.parent.glob('mt5-temp-2711*')), 'Conflicting unit')
        trusted(Path('/etc/30na-login/mt5-owner.env'))
        trusted(Path('/usr/local/sbin/mt5-account'))
        need(ADAPTER.read_bytes()==(original/'deploy/accounts/catalogue_v2.py').read_bytes(),
             'Review installed catalogue helper')
        idle()
    run('nginx','-t')
    portal = (WEB/'projects.html').read_text()
    before, prior, css, styled = style_portal.planned(domain,False)
    after = gateway(styled, domain, owner)
    page = home(portal,domain,False).encode()
    accepted = home(portal,domain,True).encode()
    html = shell(src).encode()
    override = unit(domain,owner).encode()
    print('Plan PASS · dashboard only · owner controls:',owner)
    if plan:
        return
    STATE.mkdir(mode=0o700)
    write(STATE/'before',before,0o600)
    if prior is not None:
        write(STATE/'skin',prior,0o600)
    write(STATE/'portal',portal.encode(),0o600)
    write(STATE/'after',after.encode(),0o600)
    write(STATE/'unit',override,0o600)
    write(STATE/'review',page,0o600)
    write(STATE/'accepted',accepted,0o600)
    try:
        if prior is None:
            write(style_portal.ASSET,css)
        elif prior!=css:
            atomic_write(style_portal.ASSET,css)
        ROOT.mkdir(mode=0o755)
        APP.mkdir(mode=0o755)
        for folder in (ROOT,APP):
            folder.chmod(0o755)
        write(ROOT/'projects.html',page)
        write(ROOT/'index.html',page)
        write(ROOT/PROFILE,html)
        write(APP/'mt5-dashboard',(src/'mt5-dashboard').read_bytes())
        for path in (src/'src/linux_mt5').rglob('*'):
            if path.is_file() and path.suffix in ('.py','.css','.html','.js'):
                dest=APP/path.relative_to(src)
                dest.parent.mkdir(parents=True,exist_ok=True)
                write(dest,path.read_bytes())
        run('runuser','-u',user,'--','/usr/bin/python3','-I','-B',APP/'mt5-dashboard','--help')
        if owner:
            write(APP/'catalogue_v2.py',(src/'deploy/accounts/catalogue_v2.py').read_bytes())
            for path,content in units(user).items():
                write(STATE/path.name,content,0o600)
                write(path,content)
        DROP.parent.mkdir(exist_ok=True)
        trusted(DROP.parent)
        write(DROP,override)
        service()
        atomic_write(SITE,after.encode())
        reload_nginx()
        probe(domain)
    except Exception:
        restore()
        raise
    print('Review both profiles before accepting. No engine action issued.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['plan','install','accept','remove'])
    parser.add_argument('domain',type=hostname)
    parser.add_argument('--sha')
    parser.add_argument('--owner-controls',action='store_true')
    parser.add_argument('--sina-approved',action='store_true')
    a=parser.parse_args()
    need(os.geteuid()==0,'Root required')
    os.environ['PATH']='/usr/sbin:/usr/bin:/sbin:/bin'
    os.umask(0o022)
    with open('/run/lock/30na-login-install.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if a.action in ('plan','install'):
            need(a.sha,'Provide target SHA')
            install(a.domain,Path('/opt/linux-mt5/review-'+a.sha),a.sha,a.owner_controls,a.action=='plan')
        elif a.action=='remove':
            if SOCK.exists():
                idle()
            restore()
        else:
            trusted(STATE)
            need((WEB/'projects.html').read_bytes()==(STATE/'portal').read_bytes(),'Projects changed since review')
            need(a.sina_approved and SITE.read_bytes()==(STATE/'after').read_bytes(),'Owner acceptance required')
            probe(a.domain)
            for name in ('projects.html','index.html'):
                need((ROOT/name).read_bytes()==(STATE/'review').read_bytes(),'Landing page changed')
            try:
                for name in ('projects.html','index.html'):
                    atomic_write(ROOT/name,(STATE/'accepted').read_bytes())
            except Exception:
                for name in ('projects.html','index.html'):
                    atomic_write(ROOT/name,(STATE/'review').read_bytes())
                raise
            print('Parallel link hidden. Runtime, authorization and frozen files retained.')


if __name__=='__main__':
    main()
