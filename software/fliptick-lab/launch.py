from pathlib import Path
import hashlib
import json
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import webbrowser

ROOT = Path(__file__).resolve().parent
PROTOCOL = 'fliptick-lab-v1'
PORT = 8771
PORTS = (PORT,)


def request(url, path, body=None):
    data = None if body is None else json.dumps(body).encode('utf-8')
    req = Request(url + path, data=data,
                  headers={'Content-Type': 'application/json'} if data else {})
    with urlopen(req, timeout=8 if data else 1) as response:
        return json.load(response)


def listening(port):
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=.15):
            return True
    except OSError:
        return False


def identity(url):
    try:
        if not listening(int(url.rsplit(':', 1)[1])):
            return {}
        value = request(url, '/api/identity')
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def compatible(info, revision):
    return (info.get('app') == PROTOCOL
            and info.get('server_revision') == revision
            and Path(info.get('root', '')).resolve() == ROOT)


def start_server(target, revision):
    with (ROOT / 'server.stdout.log').open('ab') as out, (ROOT / 'server.stderr.log').open('ab') as err:
        child = subprocess.Popen(
            [sys.executable, '-u', str(ROOT / 'server.py'), '--port', str(PORT)],
            cwd=ROOT, stdout=out, stderr=err,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    for _ in range(40):
        if compatible(identity(target), revision):
            return
        if child.poll() is not None:
            raise RuntimeError('启动失败，请查看 server.stderr.log')
        time.sleep(.2)
    raise RuntimeError('服务启动超时')


def ensure_server():
    revision = hashlib.sha256(b''.join((ROOT/name).read_bytes() for name in ('server.py','recordings.py'))).hexdigest()
    target = f'http://127.0.0.1:{PORT}'
    info = identity(target)
    if compatible(info, revision):
        return target
    previous = None
    if info:
        if info.get('app') != PROTOCOL or Path(info.get('root', '')).resolve() != ROOT:
            raise RuntimeError('8771端口被其他服务占用')
        if request(target, '/api/recordings').get('active'):
            raise RuntimeError('正在录制，请结束录制后再更新网页服务')
        previous = request(target, '/api/state?after=999999999')
        try:
            request(target, '/api/shutdown', {})
        except HTTPError as exc:
            if exc.code != 404:
                raise
            raise RuntimeError('旧后台不支持原端口更新，请关闭旧后台后重新启动') from exc
        end = time.monotonic() + 8
        while listening(PORT) and time.monotonic() < end:
            time.sleep(.1)
        if listening(PORT):
            raise RuntimeError('旧后台尚未释放8771端口')
    elif listening(PORT):
        raise RuntimeError('8771端口被其他服务占用')
    start_server(target, revision)
    if previous and previous.get('connected') and previous.get('port'):
        request(target, '/api/connect', {'port': previous['port']})
        mode = (previous.get('state') or {}).get('mode')
        if mode in ('real', 'sim'):
            request(target, '/api/command', {'cmd': 'mode', 'value': mode})
    return target


def main():
    print('正在检查并打开 FlipTick Lab，请稍候…', flush=True)
    try:
        url = ensure_server()
    except (OSError, ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc))
    print('FlipTick Lab ' + url, flush=True)
    if not webbrowser.open(url):
        raise SystemExit('无法打开默认浏览器，请手动打开上方地址')


if __name__ == '__main__':
    main()
