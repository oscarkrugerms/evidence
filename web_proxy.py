"""Bounded, loopback-only HTTPS CONNECT proxy; pin validated public IPs per tunnel."""
import socket, socketserver, select, threading, contextlib

def endpoint(authority):
    from urllib.parse import urlsplit
    from web_evidence import public_url
    p=urlsplit("https://"+authority)
    if p.path or p.query or p.fragment or p.port!=443 or p.username or p.password:
        raise ValueError("CONNECT requer host público e porta 443")
    _,ips=public_url("https://"+authority)
    return ips

class Tunnel(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(10)
        try:
            line=self.rfile.readline(4097)
            if len(line)>4096:raise ValueError("Linha excessiva")
            method,authority,version=line.decode("ascii").strip().split()
            if method!="CONNECT" or version not in ("HTTP/1.0","HTTP/1.1"):raise ValueError("Somente CONNECT HTTPS")
            total=0
            while True:
                line=self.rfile.readline(4097);total+=len(line)
                if not line or len(line)>4096 or total>16384:raise ValueError("Cabeçalho inválido")
                if line in (b"\r\n",b"\n"):break
            ips=endpoint(authority)
            # Numeric IP only; no second DNS resolution of hostname.
            remote=None
            for ip in ips:
                try:remote=socket.create_connection((ip,443),timeout=10);break
                except OSError:continue
            if remote is None:raise OSError("Destino indisponível")
        except (ValueError,OSError,UnicodeError):
            self.connection.sendall(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n");return
        with remote:
            self.connection.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            self.connection.settimeout(15);remote.settimeout(15)
            try:
                while True:
                    ready,_,_=select.select([self.connection,remote],[],[],15)
                    if not ready:return
                    for src in ready:
                        chunk=src.recv(65536)
                        if not chunk:return
                        (remote if src is self.connection else self.connection).sendall(chunk)
            except OSError:return

class Server(socketserver.ThreadingTCPServer):
    daemon_threads=True
    allow_reuse_address=True
    def __init__(self):
        self.slots=threading.BoundedSemaphore(32)
        super().__init__(("127.0.0.1",0),Tunnel)
    def process_request(self,request,address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request);return
        try:super().process_request(request,address)
        except BaseException:self.slots.release();raise
    def process_request_thread(self,*args):
        try:super().process_request_thread(*args)
        finally:self.slots.release()

@contextlib.contextmanager
def pinned_proxy():
    with Server() as server:
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        try:yield "http://127.0.0.1:"+str(server.server_address[1])
        finally:server.shutdown();worker.join()
