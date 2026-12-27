"""Install/remove the fixed 013 account-control socket, never execute a job."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import socket
import subprocess

from gateway import hostname
import review_27_15 as review
import temp_27_11 as old

APP=Path('/opt/linux-mt5/013-broker-control')
STATE=Path('/var/lib/30na-login/013-broker-jobs')
PRIVATE=Path('/run/mt5-013-control/private.sock')
MOUNT=Path('/run/mt5-013-control.sock')
UNIT=old.DROP.parent.parent
SOCK=UNIT/'mt5-013-control.socket'
HANDLER=UNIT/'mt5-013-control@.service'
WORKER=UNIT/'mt5-013-broker-job.service'
DROP=old.DROP.parent/'013-account-control.conf'
SCRIPT=APP/'web_account_control.py'


def units():
    return {
        SOCK:b"""[Socket]
ListenStream=/run/mt5-013-control/private.sock
SocketUser=linux-mt5
SocketMode=0600
DirectoryMode=0700
Accept=yes
MaxConnections=4
RemoveOnStop=yes
""",
        HANDLER:f"""[Service]
ExecStart=/usr/bin/python3 -I -B {SCRIPT} serve
StandardInput=socket
StandardOutput=socket
StandardError=null
UMask=0077
LimitCORE=0
RuntimeMaxSec=30
""".encode(),
        WORKER:f"""[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I -B {SCRIPT} worker
StandardInput=null
StandardOutput=null
StandardError=null
UMask=0077
LimitCORE=0
TimeoutStartSec=900
""".encode(),
        DROP:f"""[Service]
Environment=MT5_013_ACCOUNT_CONTROL=1
BindReadOnlyPaths={PRIVATE}:{MOUNT}
[Unit]
Requires={SOCK.name}
After={SOCK.name}
""".encode(),
    }


def source(sha):
    path=Path('/opt/linux-mt5/review-'+sha)
    review.verify_source(path,sha)
    old.trusted(review.STATE)
    old.need(old.DROP.read_bytes()==(review.STATE/'after').read_bytes(),'Unexpected review override')
    api=Path('src/linux_mt5/dashboard/api.py')
    old.need((path/api).read_bytes()==(review.APP/api).read_bytes()
             and b'MT5_013_ACCOUNT_CONTROL' in (path/api).read_bytes(),'Exact account control dashboard not installed')
    result=path/'deploy/accounts/web_account_control.py'
    old.trusted(result)
    return result


def probe():
    old.trusted(PRIVATE.parent)
    old.need(PRIVATE.parent.stat().st_mode & 0o777==0o700,'Private socket directory mode')
    pid=subprocess.check_output(['systemctl','show',old.SERVICE,'-p','MainPID','--value'],text=True).strip()
    old.need(pid.isdigit() and int(pid)>1 and (Path('/proc')/pid/'root'/MOUNT.relative_to('/')).samefile(PRIVATE),
             'Dashboard control socket mount missing')
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as peer:
        peer.settimeout(10)
        peer.connect(str(PRIVATE))
        peer.sendall(b'{"action":"status"}')
        peer.shutdown(socket.SHUT_WR)
        with peer.makefile('rb') as reply:
            value=json.loads(reply.read(65537))
    old.need(value.get('available') is True and value.get('trading_authorized') is False,
             'Read-only account job status unavailable')
    print('Account control socket and mount PASS · status only; no job launched')


def install(sha):
    src=source(sha)
    old.idle()
    old.need(not APP.exists() and not any(p.exists() for p in units()),'Existing account control; remove before upgrade')
    if not STATE.exists():
        STATE.mkdir(mode=0o700)
    old.trusted(STATE)
    old.need(STATE.stat().st_mode & 0o777==0o700,'Unsafe job state directory')
    app_created=False
    created=[]
    try:
        APP.mkdir(mode=0o755)
        app_created=True
        old.write(SCRIPT,src.read_bytes())
        for path,data in units().items():
            old.write(path,data)
            created.append(path)
        old.run('systemctl','daemon-reload')
        old.run('systemctl','start',SOCK.name)
        old.service()
        probe()
    except Exception:
        subprocess.run(['systemctl','stop',SOCK.name],check=False)
        for path in created:
            path.unlink()
        if app_created:
            SCRIPT.unlink(missing_ok=True)
            APP.rmdir()
        old.service()
        raise


def remove():
    old.trusted(APP)
    old.trusted(STATE)
    old.idle()
    for path,data in units().items():
        old.trusted(path)
        old.need(path.read_bytes()==data,'Unrecognized account control unit')
    old.run('systemctl','stop',SOCK.name)
    try:
        active=subprocess.check_output(['systemctl','show',WORKER.name,'-p','ActiveState','--value'],text=True).strip()
        old.need(active in ('inactive','failed'),'Account job running; stop removal')
        # Never destroy durable job evidence or cancel a queued/running job.
        jobpath=STATE/'job.json'
        if jobpath.exists():
            old.trusted(jobpath)
            old.need(json.loads(jobpath.read_text())['state'] not in ('queued','running'),
                     'Interrupted or pending account job needs owner review')
        for path in units():
            path.unlink()
        SCRIPT.unlink()
        APP.rmdir()
        old.service()
    except Exception:
        if SOCK.exists():
            old.run('systemctl','start',SOCK.name)
            old.service()
        raise
    print('Account control removed; durable job evidence and registered accounts retained')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['install','remove'])
    parser.add_argument('domain',type=hostname)
    parser.add_argument('--sha')
    a=parser.parse_args()
    old.need(os.geteuid()==0,'Root required')
    os.environ['PATH']='/usr/sbin:/usr/bin:/sbin:/bin'
    os.umask(0o022)
    with open('/run/lock/30na-login-install.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if a.action=='install':
            old.need(a.sha and re.fullmatch(r'[0-9a-f]{40}',a.sha),'Pinned Linux-MT5 SHA required')
            install(a.sha)
        else:
            remove()


if __name__=='__main__':
    main()
