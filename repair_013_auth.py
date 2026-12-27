"""Owner-run 013: explicit broker-account delegation + sign-in route repair.

No engine/terminal control, password, identity substitution or account mutation.
"""
import argparse
from collections import Counter
import fcntl
import os
from pathlib import Path
import re
import subprocess
import time

from gateway import hostname
from register_eurusd_test import atomic_write, check_status
from user_admin import PRIVATE, lookup, read_settings
from user_web import account_email, flag
import review_27_15 as review
import temp_27_11 as old

ANCHOR = '    location = /oauth2/start { proxy_pass http://127.0.0.1:4180; }'
SIGNIN = '    location = /oauth2/sign_in { return 302 /login/; }\n'
GRANT = old.DROP.parent / '013-broker-delegate.conf'
SUBJECT = re.compile(r'[A-Za-z0-9._@:+-]{1,128}')


def signin_route(text, remove=False):
    old.need(text.count(ANCHOR)==1, 'Unexpected OAuth2 gateway; no change')
    if remove:
        return text.replace(SIGNIN, '', 1) if SIGNIN in text else text
    if SIGNIN in text:
        return text
    old.need(not re.search(r'location\s+[^\n{]*\/oauth2\/sign_in\b', text),
             'Conflicting sign-in route')
    return old.once(text, ANCHOR, SIGNIN+ANCHOR)


def probe_signin(domain, remove=False):
    # nginx reload is asynchronous; an old worker can return the previous
    # status before the new configuration has taken effect.
    if not remove:
        active = subprocess.check_output(['nginx','-T'], stderr=subprocess.DEVNULL, text=True)
        old.need(active.count(SIGNIN.strip())==1,
                 'Sign-in route not present exactly once in active Nginx config')
    deadline = time.monotonic() + 20
    options = ('--noproxy','*','--resolve',f'{domain}:443:127.0.0.1')
    while True:
        try:
            if not remove:
                check_status('https://'+domain+'/oauth2/sign_in','302',*options)
            check_status('https://'+domain+'/projects/','302',*options)
            return
        except (RuntimeError, subprocess.CalledProcessError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.5)


def fix_signin(domain, remove=False):
    saved = old.STATE/'after'
    for path in (old.SITE, saved):
        old.trusted(path)
    original = old.SITE.read_bytes()
    old.need(original == saved.read_bytes(), 'Gateway changed; stop')
    updated = signin_route(original.decode(), remove).encode()
    if updated == original:
        print('Sign-in route already in requested state')
        return
    old.idle()
    try:
        atomic_write(old.SITE, updated)
        old.reload_nginx()
        probe_signin(domain, remove)
        atomic_write(saved, updated)
    except Exception:
        atomic_write(old.SITE, original)
        atomic_write(saved, original)
        old.reload_nginx()
        raise
    print('Sign-in route '+('restored' if remove else 'PASS · redirects to /login/'))


def grant_bytes(actor):
    old.need(isinstance(actor,str) and SUBJECT.fullmatch(actor), 'Invalid subject')
    return ('[Service]\nEnvironment=MT5_ACCOUNT_DELEGATES='+actor+'\n').encode()


def authorized_subject(domain, email):
    settings = read_settings(PRIVATE/'installation')
    old.need(settings['domain']==domain, 'Configured domain differs')
    owner_email = settings['operator'].lower()
    owner = read_settings(PRIVATE.parent/'mt5-owner.env')['MT5_LOGIN_SUBJECT']
    owner_record = lookup(domain, owner_email)
    # The original owner was established from a verified browser session.
    # Require its immutable Keycloak ID to match the pinned actor before using
    # another ID from the same realm: never guess a subject from email/name.
    old.need(owner_record['id']==owner, 'Owner subject / Keycloak ID mismatch; stop for verified browser review')
    try:
        email=account_email(email,owner_email.rpartition('@')[2])
    except argparse.ArgumentTypeError:
        raise ValueError('Invalid username/email; use the complete configured email address') from None
    old.need(email!=owner_email, 'Owner already has access')
    old.need(flag(email,'admin').is_file() and not flag(email,'disabled').exists(),
             'Selected user is not an enabled Shared Login administrator')
    record=lookup(domain,email)
    old.need(record.get('enabled') is True and record.get('emailVerified') is True,
             'User must be enabled and verified')
    actor=record['id']
    old.need(actor!=owner and SUBJECT.fullmatch(actor), 'Invalid delegated identity')
    return actor


def verify_review(sha):
    old.trusted(review.STATE)
    old.trusted(old.DROP)
    old.need(old.DROP.read_bytes()==(review.STATE/'after').read_bytes(),'Unexpected review override')
    src=Path('/opt/linux-mt5/review-'+sha)
    review.verify_source(src,sha)
    path=Path('src/linux_mt5/dashboard/__main__.py')
    old.need((review.APP/path).read_bytes()==(src/path).read_bytes()
             and b'MT5_ACCOUNT_DELEGATES' in (src/path).read_bytes(),
             'Exact account delegation review is not installed')


def update_grant(domain, sha, revoke=False, email=None):
    verify_review(sha)
    old.trusted(GRANT.parent)
    old.idle()
    previous=None
    if GRANT.exists():
        old.trusted(GRANT)
        previous=GRANT.read_bytes()
        old.need(re.fullmatch(rb'\[Service\]\nEnvironment=MT5_ACCOUNT_DELEGATES=[A-Za-z0-9._@:+-]{1,128}\n',previous),
                 'Unrecognized existing grant')
    if revoke:
        target=None
    else:
        email=(email if email is not None else input('Enter the new full administrator username or email: ')).strip()
        actor=authorized_subject(domain,email)
        target=grant_bytes(actor)
        if previous is not None and previous!=target:
            old.need(input('Replace the existing broker-only delegate? Type yes: ').strip()=='yes','Cancelled')
    if target==previous:
        print('Broker-only delegation already in requested state')
        return
    try:
        if target is None:
            GRANT.unlink(missing_ok=True)
        elif previous is None:
            old.write(GRANT,target,0o600)
        else:
            atomic_write(GRANT,target)
        old.service()
    except Exception:
        if previous is None:
            GRANT.unlink(missing_ok=True)
        elif GRANT.exists():
            atomic_write(GRANT,previous)
        else:
            old.write(GRANT,previous,0o600)
        old.service()
        raise
    print('Broker-only delegation '+('revoked' if revoke else 'installed')+'; owner and engine permissions unchanged')


def log_categories(lines):
    rules = {
        'csrf_cookie_or_state':r'csrf|state mismatch|state parameter',
        'authorization_code_redemption':r'redeeming code|invalid_grant|code.*already.*used',
        'identity_or_email':r'email.*(?:missing|verified|unauthori[sz]ed)|validate.*email',
        'token_validation':r'(?:token|oidc).*(?:invalid|verification|validate|expired)',
        'redirect':r'invalid redirect|redirect.*(?:denied|invalid)',
        'upstream_connection':r'connection refused|deadline exceeded|timeout|dial tcp',
        'session_cookie':r'cookie.*(?:invalid|large|decode|error)',
    }
    counts=Counter()
    for line in lines:
        if not re.search(r'error|failed|invalid|csrf|denied',line,re.I):
            continue
        found=False
        for label, pattern in rules.items():
            if re.search(pattern,line,re.I):
                counts[label]+=1
                found=True
        if not found:
            counts['unclassified_errors']+=1
    return dict(counts)


def diagnose(domain):
    settings=read_settings(PRIVATE/'installation')
    old.need(settings['domain']==domain,'Configured domain differs')
    owner=read_settings(PRIVATE.parent/'mt5-owner.env')['MT5_LOGIN_SUBJECT']
    record=lookup(domain,settings['operator'])
    print('Configured owner login (local only): '+settings['operator'])
    print('OWNER_SUBJECT_MATCH='+str(record['id']==owner).lower())
    pid=subprocess.check_output(['systemctl','show',old.SERVICE,'-p','MainPID','--value'],text=True).strip()
    if pid.isdigit() and int(pid)>1:
        env=(Path('/proc')/pid/'environ').read_bytes().split(b'\0')
        print('DASHBOARD_OWNER_MATCH='+str(b'MT5_LOGIN_SUBJECT='+owner.encode() in env).lower())
        print('DELEGATE_CONFIG_LOADED='+str(any(e.startswith(b'MT5_ACCOUNT_DELEGATES=') for e in env)).lower())
    journal=subprocess.check_output(['journalctl','-u','30na-oauth2-proxy.service','--since','2 hours ago',
                                     '--no-pager','-o','cat'],text=True,errors='replace')
    print('OAuth callback error categories (no raw logs): '+str(log_categories(journal.splitlines())))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['fix-signin','restore-signin','grant','revoke','diagnose'])
    parser.add_argument('domain',type=hostname)
    parser.add_argument('--sha')
    parser.add_argument('--email', help='Exact delegated administrator email (grant only)')
    a=parser.parse_args()
    old.need(os.geteuid()==0,'Root required')
    os.environ['PATH']='/usr/sbin:/usr/bin:/sbin:/bin'
    os.umask(0o022)
    with open('/run/lock/30na-login-install.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if a.action in ('grant','revoke'):
            old.need(a.sha and re.fullmatch(r'[0-9a-f]{40}',a.sha),'Pinned Linux-MT5 SHA required')
            old.need(a.action=='grant' or a.email is None, '--email is only valid for grant')
            update_grant(a.domain,a.sha,a.action=='revoke',a.email)
        elif a.action=='diagnose':
            diagnose(a.domain)
        else:
            fix_signin(a.domain,a.action=='restore-signin')


if __name__=='__main__':
    main()
