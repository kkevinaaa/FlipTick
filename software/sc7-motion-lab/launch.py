"""Open an existing viewer, or start a local bridge and open its page."""
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen
import webbrowser

URL = 'http://127.0.0.1:8766'

def alive():
    try:
        with urlopen(URL + '/api/ports', timeout=1) as response:
            return response.status == 200
    except OSError:
        return False

if not alive():
    root = Path(__file__).resolve().parent
    with (root / 'server.stdout.log').open('ab') as out, (root / 'server.stderr.log').open('ab') as err:
        process = subprocess.Popen(
            [sys.executable, '-u', str(root / 'server.py')], cwd=root,
            stdout=out, stderr=err, creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(30):
        if alive():
            break
        if process.poll() is not None:
            raise SystemExit('Viewer failed to start; see server.stderr.log')
        time.sleep(.2)
    else:
        raise SystemExit('Viewer startup timed out; see server.stderr.log')
webbrowser.open(URL)
