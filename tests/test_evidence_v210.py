import tempfile, unittest, subprocess, shutil, json, os, time
from pathlib import Path
from unittest.mock import patch
from core import Session, manifest, hashfile, verify
from reports import publish
from temporal import Anchors, final_seal, verify_seal, supplement, upgrade, export_supplement
from assinatura import sign_pdf, pdf_parts
class Seal(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.dir=Path(self.tmp.name)
        self.s=Session.create(self.dir,"prints","Fictício","Teste","", (0,0,100,100));self.root=self.s.root
    def tearDown(self):
        self.s.close();self.tmp.cleanup()
    def finish(self):
        self.s.event("encerramento");publish(self.s)
    def test_offline_seal_immutable(self):
        self.finish();before=hashfile(self.root/"SHA256SUMS.txt")
        folder=final_seal(self.root)
        self.assertEqual(before,hashfile(self.root/"SHA256SUMS.txt"))
        self.assertIn("OK",verify_seal(self.root,folder)["integridade"])
        self.assertTrue(export_supplement(self.root).exists())
        self.assertNotEqual(folder,final_seal(self.root))
    def test_marks_and_tamper(self):
        with patch("temporal.ntp_all",return_value=[{"servidor":"teste","offset_ms":1}]):
            anchors=Anchors(self.root,False,True);anchors.mark(self.s,"inicio")
            self.s.event("observacao",texto="teste");anchors.last-=61;anchors.tick(self.s)
            self.finish();anchors.mark(self.s,"fim");anchors.close()
        folder=final_seal(self.root);self.assertIn("OK",verify_seal(self.root,folder)["integridade"])
        p=next((supplement(self.root)/"Marcos").glob("*inicio*.resultado.json"))
        p.write_text("{}",encoding="utf-8")
        with self.assertRaises(ValueError):verify_seal(self.root,folder)
    def test_compromisso(self):
        self.finish();folder=final_seal(self.root)
        p=folder/"Compromisso.json";j=json.loads(p.read_bytes());j["manifesto"]="0"*64;p.write_text(json.dumps(j),encoding="utf-8")
        with self.assertRaises(ValueError):verify_seal(self.root,folder)
    def test_ots_mock_upgrade_preserves(self):
        self.finish();folder=final_seal(self.root)
        proof=folder/"Compromisso.json.ots";proof.write_bytes(b"old")
        def fake(action,p):
            p.write_bytes(b"new");return {"estado":"solicitado_nao_verificado"}
        with patch("temporal.ots",side_effect=fake):upgrade(self.root)
        self.assertEqual(proof.read_bytes(),b"new")
        self.assertEqual(next(folder.glob("*.bak-*")).read_bytes(),b"old")
    @unittest.skipUnless(shutil.which("openssl"),"OpenSSL ausente")
    def test_real_cms_pdf_bytes(self):
        self.finish();key=self.dir/"key.pem";cert=self.dir/"cert.pem"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-keyout",str(key),"-out",str(cert),"-nodes","-subj","/CN=Teste local","-days","1"],check=True,capture_output=True)
        def sign(b):
            return subprocess.run(["openssl","cms","-sign","-binary","-cades","-md","sha256","-signer",str(cert),"-inkey",str(key),"-outform","DER"],input=b,check=True,capture_output=True).stdout
        def check(b,sig):
            a=self.dir/"data";c=self.dir/"sig";a.write_bytes(b);c.write_bytes(sig)
            return subprocess.run(["openssl","cms","-verify","-binary","-inform","DER","-in",str(c),"-content",str(a),"-noverify","-out",os.devnull],capture_output=True).returncode
        original=hashfile(self.root/"Relatorio.pdf")
        data=sign_pdf(self.root/"Relatorio.pdf",sign);b,c=pdf_parts(data)
        self.assertEqual(check(b,c),0);self.assertNotEqual(check(b+b"x",c),0)
        self.assertEqual(original,hashfile(self.root/"Relatorio.pdf"))
        with self.assertRaises(ValueError):pdf_parts(data+b"\n")
