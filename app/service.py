"""Loopback HTTP service. A random launch key is given only to the parent app."""
import fcntl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import signal
import subprocess
import sys

HERE = Path(__file__).resolve().parent
STORE = Path.home() / "Library/Application Support/Unify Coding"
sys.path.insert(0, str(HERE))


def trusted_adapter():
    """Opt in on a specific Mac by pinning the installed adapter's CDHash."""
    path = STORE / "adapter.cdhash"
    bundle = "/Applications/AgentDeck.app"
    if not path.is_file():
        return False
    try:
        expected = path.read_text(encoding="ascii").strip()
        if not re.fullmatch("[0-9a-f]{40}", expected):
            return False
        subprocess.run(["/usr/bin/codesign", "--verify", "--strict", bundle],
                       capture_output=True, check=True, timeout=12)
        info = subprocess.run(["/usr/bin/codesign", "--display", "-vvv", bundle],
                              capture_output=True, text=True, check=True, timeout=6)
        details = info.stderr.splitlines()
        return ("Identifier=local.agentdeck.standalone" in details
                and "CDHash=" + expected in details)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def connect(origin):
    if trusted_adapter():
        from compat import Connector
    else:
        from standalone import Connector
    return Connector(origin)


class Local(BaseHTTPRequestHandler):
    timeout=30
    def log_message(self,*args):pass
    def answer(self,value,status=200,mime='application/json'):
        blob=value if isinstance(value,bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(blob)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        policy=("default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self' 'nonce-"+self.server.nonce+
                "'; img-src 'self' data:; connect-src 'self'; frame-src http://127.0.0.1:*; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('Content-Security-Policy',policy)
        self.end_headers()
        try:self.wfile.write(blob)
        except (ConnectionError,BrokenPipeError):pass

    def allowed(self):
        return self.headers.get_all('Host')==[self.server.link.origin[7:]]

    def do_GET(self):
        if not self.allowed():return self.answer({},403)
        if self.path=='/':
            html=(HERE/'index.html').read_bytes().replace(b'__UC_NONCE__',self.server.nonce.encode())
            return self.answer(html,200,'text/html')
        if self.path in ('/terminal.js','/terminal.css'):
            js=self.path.endswith('.js')
            return self.answer((HERE/self.path[1:]).read_bytes(),200,
                               'application/javascript' if js else 'text/css')
        return self.answer({},404)

    def do_POST(self):
        link=self.server.link
        if not (self.path=='/rpc' and self.allowed() and self.headers.get_all('Origin')==[link.origin]
            and self.headers.get_content_type()=='application/json'
            and secrets.compare_digest(self.headers.get('X-Unify','').encode(),link.key.encode())):
            return self.answer({},403)
        try:
            n=int(self.headers['Content-Length'])
            if not 0<n<=1024*1024:raise ValueError('请求过长。')
            req=json.loads(self.rfile.read(n))
            if not isinstance(req,dict):
                raise ValueError('请求格式无效。')
            self.answer(link.perform(req))
        except (KeyError,TypeError,AttributeError,IndexError):
            self.answer({'error':'设备或会话已变化，请刷新。'},400)
        except (UnicodeError, json.JSONDecodeError, RecursionError):
            self.answer({'error':'请求格式无效。'},400)
        except ValueError as err:
            self.answer({'error':str(err)[:300]},400)
        except (subprocess.TimeoutExpired,TimeoutError):
            self.answer({'error':'连接超时，请检查网络后重试。'},408)
        except Exception:
            self.answer({'error':'无法完成操作，请检查本机环境、账户权限和目录。'},500)

def main():
    os.umask(0o077)
    STORE.mkdir(mode=0o700,parents=True,exist_ok=True)
    lock=(STORE/'desktop.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    web=ThreadingHTTPServer(('127.0.0.1',0),Local)
    link=web.link=connect('http://127.0.0.1:'+str(web.server_port))
    web.nonce=secrets.token_urlsafe(24)
    owner=os.getppid()
    def stop(*args): raise SystemExit()
    signal.signal(signal.SIGTERM,stop)
    web.timeout=.75
    try:
        print(link.origin+'/#key='+link.key,flush=True)
        while os.getppid()==owner:web.handle_request()
    finally:
        web.server_close()
        link.close()
        lock.close()

if __name__=='__main__':main()
