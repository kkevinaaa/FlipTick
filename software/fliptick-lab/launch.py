from pathlib import Path
import json
import subprocess
import sys
import time
from urllib.request import urlopen
import webbrowser

URL='http://127.0.0.1:8767'
def alive():
    try:
        with urlopen(URL+'/api/identity',timeout=1) as response:
            return json.load(response).get('app')=='fliptick-lab-v1'
    except (OSError,ValueError):
        return False

if not alive():
    root=Path(__file__).resolve().parent
    with (root/'server.stdout.log').open('ab') as out,(root/'server.stderr.log').open('ab') as err:
        child=subprocess.Popen([sys.executable,'-u',str(root/'server.py')],cwd=root,
            stdout=out,stderr=err,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    for _ in range(40):
        if alive():break
        if child.poll() is not None:raise SystemExit('启动失败，请查看 server.stderr.log')
        time.sleep(.2)
    else:raise SystemExit('服务启动超时')
webbrowser.open(URL)
