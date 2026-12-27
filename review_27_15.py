"""Owner-run, reversible 27-15 UI-only review on the installed 27-11 overlay."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import shutil
import subprocess

from gateway import hostname
from register_eurusd_test import atomic_write, check_status
import temp_27_11 as old

APP = Path('/opt/linux-mt5/review-ui-27-15')
STATE = Path('/var/lib/30na-login/.review-27-15')
PAGES = (old.ROOT/'projects.html', old.ROOT/'index.html')
REVIEW_LABEL = '27-15'
ROUTES = tuple(f'2715-{p}{m}.html' for p in ('blue','yellow') for m in ('','-mobile'))


def portal(text):
    """Change only the two existing profile cards; preserve management and other projects."""
    for profile, version in (('yellow','V3.0.1D'),('blue','V3.0.1L')):
        previous = f'/linux-mt5-preview-27-13/linux-mt5-preview-27-13.html?profile={profile}'
        target = f'/linux-mt5/2715-{profile}.html'
        text = old.once(text, f'href="{previous}"', f'href="{target}"')
        label = f'Open Profile {profile.title()}</a>'
        text = old.once(text, label, f'Open Profile {profile.title()} · {version}</a><a href="/linux-mt5/2715-{profile}-mobile.html">Mobile · V3.0.3-M</a>')
    text = text.replace('27-13 · Connected profiles','27-15 · Connected profiles').replace('Independent profile · 27-14','Independent profile')
    return text


def require_existing():
    for item in (old.STATE, old.APP, old.DROP, old.SOCK, old.HANDLER, *PAGES):
        old.trusted(item)
    old.need(old.DROP.read_bytes() == (old.STATE/'unit').read_bytes(), '27-11 dashboard override changed')
    old.need(old.SITE.read_bytes() == (old.STATE/'after').read_bytes(), '27-11 gateway changed')
    old.need(b'--manage-accounts' in old.DROP.read_bytes(), 'Existing owner controls required; no privilege change performed')
    old.idle()


def verify_source(src, sha):
    old.trusted(src)
    old.need(re.fullmatch(r'[0-9a-f]{40}',sha), 'Full pinned SHA required')
    git = lambda *a: subprocess.check_output(['git','-C',str(src),*a],text=True).strip()
    old.need(git('rev-parse','HEAD') == sha and not git('status','--porcelain','--ignored'), 'Wrong or dirty checkout')
    old.need(git('merge-base',old.TARGET,sha)==old.TARGET,'27-11 ancestry required')
    changed=git('diff','--name-only',old.TARGET,sha).splitlines()
    allowed=('src/linux_mt5/dashboard/', 'tests/', 'docs/')
    old.need(all(x.startswith(allowed) or x in ('README.md','CHANGELOG.md','deploy/accounts/web_account_control.py') for x in changed),'Non-dashboard changes require separate deployment')
    old.need((src/'deploy/accounts/catalogue_v2.py').read_bytes()==(old.APP/'catalogue_v2.py').read_bytes(),'Catalogue helper differs')
    for path in ROUTES:
        old.need((src/'src/linux_mt5/dashboard/assets'/path).is_file(),'Candidate route missing')


def probe(domain):
    for route in ROUTES:
        check_status('https://'+domain+'/linux-mt5/'+route,'302','--resolve',f'{domain}:443:127.0.0.1')


def install(domain, sha, plan):
    require_existing()
    old.need(not APP.exists() and not STATE.exists(),'Existing 27-15 review; remove first')
    src=Path('/opt/linux-mt5/review-'+sha)
    verify_source(src,sha)
    original=old.DROP.read_bytes()
    updated=old.once(original.decode(),str(old.APP)+'/mt5-dashboard',str(APP)+'/mt5-dashboard').encode()
    pages=[(p.read_bytes(),portal(p.read_text()).encode()) for p in PAGES]
    print('Plan PASS · existing guarded permissions retained; dashboard restart only')
    if plan:return
    STATE.mkdir(mode=0o700)
    old.write(STATE/'before',original,0o600);old.write(STATE/'after',updated,0o600)
    for p,(before,after) in zip(PAGES,pages):
        old.write(STATE/(p.name+'.before'),before,0o600);old.write(STATE/(p.name+'.after'),after,0o600)
    try:
        APP.mkdir(mode=0o755)
        old.write(APP/'mt5-dashboard',(src/'mt5-dashboard').read_bytes())
        for path in (src/'src/linux_mt5').rglob('*'):
            if path.is_file() and path.suffix in ('.py','.css','.html','.js'):
                old.trusted(path)
                dest=APP/path.relative_to(src);dest.parent.mkdir(parents=True,exist_ok=True);old.write(dest,path.read_bytes())
        atomic_write(old.DROP,updated)
        old.service();probe(domain)
    except Exception:
        atomic_write(old.DROP,original);old.service()
        shutil.rmtree(APP,ignore_errors=True);shutil.rmtree(STATE)
        raise
    print('Candidate routes ready for authenticated review; Projects unchanged')


def finish(domain, accept):
    old.trusted(STATE);old.trusted(APP);old.idle()
    old.need(old.DROP.read_bytes()==(STATE/'after').read_bytes(),'Dashboard override changed; stop')
    old.need(old.SITE.read_bytes()==(old.STATE/'after').read_bytes(),'Gateway changed; stop')
    for p in PAGES:
        old.need(p.read_bytes() in ((STATE/(p.name+'.before')).read_bytes(),(STATE/(p.name+'.after')).read_bytes()),'Projects changed; stop')
    if accept:
        probe(domain)
        try:
            for p in PAGES:atomic_write(p,(STATE/(p.name+'.after')).read_bytes())
        except Exception:
            for p in PAGES:atomic_write(p,(STATE/(p.name+'.before')).read_bytes())
            raise
        print(f'Projects now opens {REVIEW_LABEL}; prior review retained for rollback')
    else:
        for p in PAGES:atomic_write(p,(STATE/(p.name+'.before')).read_bytes())
        atomic_write(old.DROP,(STATE/'before').read_bytes());old.service()
        shutil.rmtree(APP);shutil.rmtree(STATE)
        print('27-11 restored; no account or trading data changed')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['plan','install','accept','remove']);parser.add_argument('domain',type=hostname)
    parser.add_argument('--sha');parser.add_argument('--sina-approved',action='store_true');a=parser.parse_args()
    old.need(os.geteuid()==0,'Root required');os.environ['PATH']='/usr/sbin:/usr/bin:/sbin:/bin';os.umask(0o022)
    with open('/run/lock/30na-login-install.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if a.action in ('plan','install'):
            old.need(a.sha and re.fullmatch(r'[0-9a-f]{40}',a.sha),'Pinned SHA required');install(a.domain,a.sha,a.action=='plan')
        else:
            old.need(a.action!='accept' or a.sina_approved,'Explicit owner approval required');finish(a.domain,a.action=='accept')

if __name__=='__main__':main()
