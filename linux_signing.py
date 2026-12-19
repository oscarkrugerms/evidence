"""PKCS#12 A1 signing: private key stays in process memory/anonymous memfd."""
import os, subprocess
from pathlib import Path

class A1:
    def __init__(self,key,cert,chain):
        self.key,self.cert,self.chain=key,cert,chain
    @classmethod
    def load(cls,path,password):
        from cryptography.hazmat.primitives.serialization.pkcs12 import load_key_and_certificates
        key,cert,chain=load_key_and_certificates(Path(path).read_bytes(),password)
        if key is None or cert is None:raise ValueError("PFX/P12 não contém chave e certificado.")
        return cls(key,cert,chain or [])
    def sign(self,data):
        from cryptography.hazmat.primitives.serialization import Encoding,PrivateFormat,NoEncryption
        from rfc3161 import executable
        fds=[]
        def mem(raw):
            fd=os.memfd_create("evidence-sign",os.MFD_CLOEXEC);fds.append(fd)
            with os.fdopen(os.dup(fd),"wb") as f:f.write(raw)
            os.lseek(fd,0,os.SEEK_SET)
            return "/proc/self/fd/"+str(fd)
        try:
            cmd=[executable(),"cms","-sign","-binary","-cades","-md","sha256","-outform","DER",
                 "-signer",mem(self.cert.public_bytes(Encoding.PEM)),
                 "-inkey",mem(self.key.private_bytes(Encoding.PEM,PrivateFormat.PKCS8,NoEncryption()))]
            if self.chain:cmd+=["-certfile",mem(b"".join(c.public_bytes(Encoding.PEM) for c in self.chain))]
            env={**os.environ,"LC_ALL":"C"}
            for k in ("OPENSSL_CONF","OPENSSL_MODULES","OPENSSL_ENGINES"):env.pop(k,None)
            p=subprocess.run(cmd,input=data,capture_output=True,pass_fds=tuple(fds),timeout=60,env=env)
            if p.returncode:raise ValueError("Falha na assinatura CMS pelo OpenSSL.")
            return p.stdout
        finally:
            for fd in fds:os.close(fd)
def choose():
    from PySide6.QtWidgets import QFileDialog,QInputDialog,QLineEdit,QApplication,QMessageBox
    parent=QApplication.activeModalWidget() or QApplication.activeWindow()
    path,_=QFileDialog.getOpenFileName(parent,"Certificado A1", "", "Certificado PKCS#12 (*.pfx *.p12)")
    if not path:return None
    password,ok=QInputDialog.getText(parent,"Certificado A1","Senha do certificado:",QLineEdit.EchoMode.Password)
    if not ok:return None
    try:return A1.load(path,password.encode("utf-8") if password else None)
    except Exception:
        QMessageBox.warning(parent,"Evidence","Não foi possível abrir o certificado A1. Verifique o arquivo e a senha.")
        return None
