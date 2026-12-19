import os, tempfile, unittest, zipfile, subprocess, shutil
from pathlib import Path
from unittest.mock import patch
from core import hashfile
import dossier

class NewDossier(unittest.TestCase):
    def test_transport_components(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);pdf=d/"signed.pdf";pdf.write_bytes(b"pdf")
            z=d/("EvidenciasID"+"a"*16+".zip");z.write_bytes(b"archive")
            v=d/"video.mp4";v.write_bytes(b"mp4")
            out=dossier.create(pdf,z,v)
            with zipfile.ZipFile(out) as a:
                self.assertEqual(set(a.namelist()),{dossier.PDF,dossier.MP4,z.name})
                self.assertEqual(a.read(dossier.MP4),v.read_bytes())
                self.assertEqual(a.read(dossier.PDF),pdf.read_bytes())
            self.assertEqual(hashfile(out),hashfile(dossier.create(pdf,z,v)))
    def test_bad_names(self):
        with tempfile.TemporaryDirectory() as td:
            z=Path(td)/"bad.zip"
            with zipfile.ZipFile(z,"w") as a:
                a.writestr("../escape",b"x")
            with self.assertRaises(ValueError):dossier.verify_bundle(z)
    def test_linux_assets(self):
        from updates import asset_names
        self.assertEqual(asset_names("3.1.0","linux"),("Evidence-3.1.0-linux-x64.zip","SHA256SUMS-linux.txt"))
        self.assertEqual(asset_names("3.1.0","win")[1],"SHA256SUMS.txt")

@unittest.skipUnless(os.name!="nt" and hasattr(os,"memfd_create") and shutil.which("openssl"),"Linux/OpenSSL")
class LinuxA1(unittest.TestCase):
    def test_real_pfx_and_cades(self):
        from cryptography import x509
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives import hashes,serialization
        from cryptography.hazmat.primitives.serialization import pkcs12
        from cryptography.x509.oid import NameOID
        from datetime import datetime,timedelta,timezone
        import assinatura
        from linux_signing import A1
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048);name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,"Evidence test")])
        now=datetime.now(timezone.utc)
        cert=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1).not_valid_before(now-timedelta(days=1)).not_valid_after(now+timedelta(days=1)).sign(key,hashes.SHA256())
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"test.p12";p.write_bytes(pkcs12.serialize_key_and_certificates(b"test",key,cert,None,serialization.BestAvailableEncryption(b"test")))
            with self.assertRaises(ValueError):A1.load(p,b"wrong")
            signer=A1.load(p,b"test");sig=assinatura.sign(b"test",signer)
            self.assertTrue(assinatura.check(b"test",sig)["assinatura_criptografica"])
            with self.assertRaises(ValueError):assinatura.check(b"tampered",sig)
            self.assertEqual(list(Path(td).iterdir()),[p])

@unittest.skipUnless(os.name!="nt" and os.environ.get("DISPLAY") and __import__("importlib").util.find_spec("Xlib"),"X11 real")
class LinuxCapture(unittest.TestCase):
    def test_x11_capture_and_record(self):
        from linux_support import bounds,Hotkeys
        from PIL import ImageGrab
        from recording import commands,locate
        rect=bounds();self.assertEqual(ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).size,rect[2:])
        h=Hotkeys(lambda i:None);h.register();h.close()
        ff,probe=locate()
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);(d/"Video").mkdir()
            cmd=commands(ff,rect,seconds=1,fps=5)
            p=subprocess.Popen(cmd,cwd=d,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            import time
            time.sleep(2)
            _,err=p.communicate(b"q\n",timeout=15)
            self.assertEqual(p.returncode,0,err.decode(errors="replace"))
            self.assertTrue(list((d/"Video").glob("*.mkv")))

if __name__=="__main__":unittest.main()
