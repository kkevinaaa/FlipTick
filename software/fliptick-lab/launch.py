from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import socket
import subprocess
import sys
import time
from urllib.request import Request, urlopen
import webbrowser

ROOT = Path(__file__).resolve().parent
PROTOCOL = 'fliptick-lab-v1'
PORTS = range(8767, 8777)


def request(url, path, body=None):
    data = None if body is None else json.dumps(body).encode('utf-8')
    req = Request(url + path, data=data,
                  headers={'Content-Type': 'application/json'} if data else {})
    with urlopen(req, timeout=8 if data else 1) as response:
        return json.load(response)


def identity(url):
    try:
        # Skip unused localhost ports promptly, including Windows retry delays.
        port = int(url.rsplit(':', 1)[1])
        with socket.create_connection(('127.0.0.1', port), timeout=.15):
            pass
        value = request(url, '/api/identity')
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def compatible(info, revision):
    return (info.get('app') == PROTOCOL
            and info.get('server_revision') == revision
            and Path(info.get('root', '')).resolve() == ROOT)


def free_port(port):
    with socket.socket() as sock:
        try:
            sock.bind(('127.0.0.1', port))
            return True
        except OSError:
            return False


def ensure_server():
    revision = hashlib.sha256((ROOT / 'server.py').read_bytes()).hexdigest()
    old = []
    target = None
    urls = [f'http://127.0.0.1:{port}' for port in PORTS]
    with ThreadPoolExecutor(max_workers=10) as pool:
        identities = list(pool.map(identity, urls))
    for url, info in zip(urls, identities):
        if compatible(info, revision):
            target = target or url
        elif info.get('app') == PROTOCOL and (
                not info.get('root') or Path(info['root']).resolve() == ROOT):
            old.append(url)
    if target is None:
        port = next((p for p in PORTS if free_port(p)), None)
        if port is None:
            raise RuntimeError('8767–8776端口均被占用，请关闭不再使用的Lab后台后重试')
        target = f'http://127.0.0.1:{port}'
        with (ROOT / 'server.stdout.log').open('ab') as out, (ROOT / 'server.stderr.log').open('ab') as err:
            child = subprocess.Popen(
                [sys.executable, '-u', str(ROOT / 'server.py'), '--port', str(port)],
                cwd=ROOT, stdout=out, stderr=err,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        for _ in range(40):
            if compatible(identity(target), revision):
                break
            if child.poll() is not None:
                raise RuntimeError('启动失败，请查看 server.stderr.log')
            time.sleep(.2)
        else:
            raise RuntimeError('服务启动超时')
    # Use the serial protocol to release the old connection; never kill processes.
    current = request(target, '/api/state?after=999999999')
    if not current.get('connected'):
        for url in old:
            previous = request(url, '/api/state?after=999999999')
            if not previous.get('connected') or not previous.get('port'):
                continue
            request(url, '/api/disconnect', {})
            try:
                request(target, '/api/connect', {'port': previous['port']})
            except Exception:
                try:
                    request(url, '/api/connect', {'port': previous['port']})
                except Exception:
                    pass
                raise RuntimeError('串口迁移失败，请在页面重新连接串口')
            break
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
