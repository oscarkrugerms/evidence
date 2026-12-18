import io,json,os,shutil,ssl,subprocess,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone,timedelta
from core import Session, digest, hashfile, verify, export_zip
from pypdf import PdfReader
from reports import publish
import audit, web_evidence as web, rfc3161 as tsa, assinatura

class Web(unittest.TestCase):
    def test_private_urls_and_secrets(self):
        for url in ("http://example.org","https://localhost","https://127.0.0.1","https://169.254.169.254","https://192.168.1.1","https://evil.local","https://aaa:bbb@example.org","https://example.org:8443","https://example.org/?%74oken=secret","https://example.org/#secret","https://example.org/\n"):
            with self.subTest(url=url),self.assertRaises(ValueError):web.public_url(url,resolve=False)
        self.assertEqual(web.public_url("https://example.org/public?a=2",resolve=False)[0].hostname,"example.org")
        with patch("socket.getaddrinfo",return_value=[(0,0,0,"",("127.0.0.1",443))]):
            with self.assertRaises(ValueError):web.public_url("https://example.org")
    def test_dossier_and_imports(self):
        from reportlab.pdfgen.canvas import Canvas
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);s=Session.create(d,"web","ficticio","ficticio","teste",None,organized=True)
            try:
                buf=io.BytesIO();c=Canvas(buf);c.drawString(10,400,"Test only");c.save();raw=buf.getvalue()
                with patch("rfc3161.fetch",side_effect=OSError("offline")):
                    r=web.remote_collect(s,"https://example.org",fetch=lambda *_:raw)
                self.assertEqual(r["estado"],"nao_conferido")
                source=d/"example.html";source.write_bytes(b"<html><script>throw 'not executed'</script></html>")
                e=web.import_archive(s,source);self.assertEqual(hashfile(s.root/e["dados"]["arquivo"]),hashfile(source))
                wacz=d/"record.wacz"
                with zipfile.ZipFile(wacz,"w") as z:z.writestr("datapackage.json","{}");z.writestr("archive/test.warc.gz",b"dummy")
                web.import_archive(s,wacz)
                s.event("fim_coleta");s.event("encerramento");self.assertIn("OK",publish(s))
                report=" ".join(p.extract_text() for p in PdfReader(s.root/"Relatorio.pdf").pages)
                self.assertIn("Preservação web",report);self.assertIn("https://example.org",report)
                self.assertIn("OK",verify(export_zip(s.root)))
                attachments={};mapping,external=audit.embed_web(s.root,s.events,attachments)
                md={n:hashfile(s.root/n) for n in mapping}
                ctx={"web_incorporados":mapping,"web_externos":external}
                self.assertEqual(audit.verify_web(s.events,md,ctx,attachments,attachments.__getitem__)[0]["estado"],"nao_conferido")
                name=next(iter(mapping));attachments[mapping[name]]=b"tampered"
                with self.assertRaises(ValueError):audit.verify_web(s.events,md,ctx,attachments,attachments.__getitem__)
            finally:s.close()
    def test_full_page_in_session(self):
        from PIL import Image
        from core import now
        with tempfile.TemporaryDirectory() as td:
            s=Session.create(td,"web","","ficticio","",None)
            try:
                b=io.BytesIO();Image.new("RGB",(20,100),"white").save(b,format="PNG")
                event=web.collect_full_page(s,"https://example.org",fetch=lambda url:(b.getvalue(),{"metodo":"Edge local (fixture)","captura":now(),"dimensoes_px":[20,100],"status":200,"url":url,"url_final":url}))
                self.assertEqual(event["dados"]["origem"],"web_local")
                self.assertEqual(s.events[-1]["tipo"],"web_http")
                s.event("encerramento");self.assertIn("OK",publish(s))
                self.assertIn("Página web integral", " ".join(p.extract_text() for p in PdfReader(s.root/"Relatorio.pdf").pages))
            finally:s.close()

    def test_bad_archive_and_network_failure(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"malicious.wacz"
            with zipfile.ZipFile(p,"w") as z:z.writestr("../bad","x")
            with self.assertRaises(ValueError):web.inspect_archive(p)
            s=Session.create(td,"web","","operator","",None)
            try:
                with self.assertRaises(OSError):web.remote_collect(s,"https://example.org",fetch=lambda *_:(_ for _ in ()).throw(OSError("offline")))
                self.assertEqual(s.events[-1]["tipo"],"falha_web")
            finally:s.close()
    def test_clock_and_report(self):
        events=[{"seq":1,"utc":"2026-12-18T12:00:00+00:00","monotonico_ns":0,"epoca_monotonica":"a"},{"seq":2,"utc":"2026-12-18T12:00:01+00:00","monotonico_ns":10**9,"epoca_monotonica":"a"},{"seq":3,"utc":"2026-12-18T12:00:30+00:00","monotonico_ns":2*10**9,"epoca_monotonica":"a"}]
        self.assertEqual(audit.clock_findings(events),[{"seq":3,"estado":"divergencia_relogio","delta_s":28.0}])
        with tempfile.TemporaryDirectory() as td:
            p=audit.export_verification({"value":"<script>test</script>"},td)
            self.assertIn("&lt;script&gt;",p.read_text(encoding="utf-8"))
            self.assertNotEqual(p,audit.export_verification({},td))
    def test_video_cross_check(self):
        with tempfile.TemporaryDirectory() as td:
            from pypdf import PdfWriter
            p=Path(td)/"sample.pdf";v=Path(td)/"video.mp4";v.write_bytes(b"not a real movie")
            w=PdfWriter();w.add_blank_page(100,100);w.add_attachment("SHA256SUMS.txt",(hashfile(v)+"  Video/Gravacao-consolidada.mp4\n").encode());w.add_attachment("Eventos.jsonl",b"")
            w.write(p)
            with patch("finalizacao.verify_embedded",return_value={}):
                self.assertIn("conferido",audit.verify_all(p,mp4=v)["mp4"])
                v.write_bytes(b"different")
                with self.assertRaises(ValueError):audit.verify_all(p,mp4=v)

@unittest.skipUnless(shutil.which("openssl"),"OpenSSL indisponível")
class Crypto(unittest.TestCase):
    def test_real_signed_pdf_and_tamper(self):
        from pypdf import PdfWriter
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            def run(*args,input=None):return subprocess.run(["openssl",*map(str,args)],input=input,capture_output=True,check=True,cwd=d).stdout
            run("req","-x509","-newkey","rsa:2048","-nodes","-days","2","-keyout","ca.key","-out","ca.pem","-subj","/CN=Test Root","-addext","basicConstraints=critical,CA:TRUE","-addext","keyUsage=critical,keyCertSign,cRLSign")
            run("req","-new","-newkey","rsa:2048","-nodes","-keyout","sign.key","-out","sign.csr","-subj","/CN=Test leaf")
            (d/"ext").write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n")
            run("x509","-req","-in","sign.csr","-CA","ca.pem","-CAkey","ca.key","-CAcreateserial","-days","2","-out","sign.pem","-extfile","ext")
            w=PdfWriter();w.add_blank_page(100,100);p=d/"base.pdf";w.write(p)
            raw=assinatura.sign_pdf(p,lambda data:run("cms","-sign","-binary","-cades","-signer","sign.pem","-inkey","sign.key","-outform","DER",input=data))
            ca=(d/"ca.pem").read_bytes();pin=digest(ssl.PEM_cert_to_DER_cert(ca.decode()))
            with patch.object(tsa,"ROOT_PIN",pin):
                result=web.verify_remote(raw,ca)
                self.assertEqual(result["estado"],"assinatura_e_cadeia_conferidas",result)
                self.assertFalse(result["timestamp_independente"])
                sig=next(web.signature_ranges(raw))[3];self.assertIsNone(web.nested_timestamp(sig))
                self.assertNotEqual(web.verify_remote(raw+b"\n",ca)["estado"],"assinatura_e_cadeia_conferidas")
                # Replace one signed metadata byte, preserving offsets and actual CMS.
                bad=raw.replace(b"/MediaBox",b"/Mediabox",1)
                self.assertNotEqual(web.verify_remote(bad,ca)["estado"],"assinatura_e_cadeia_conferidas")
    def test_real_timestamp_token_and_tamper(self):
        from test_evidence_v240 import Timestamp
        Timestamp.setUpClass()
        try:
            fixture=Timestamp()
            with tempfile.TemporaryDirectory() as td,patch.multiple(tsa,**fixture.pins):
                d=Path(td);data=b"exact synthetic CMS signature value";(d/"data").write_bytes(data)
                q=tsa.run("ts","-query","-sha256","-data",d/"data","-cert")
                (d/"reply").write_bytes(fixture.reply(q))
                token=tsa.run("ts","-reply","-in",d/"reply","-token_out")
                self.assertTrue(web._check_token(data,token,fixture.root,fixture.leaf).endswith("+00:00"))
                with self.assertRaises(ValueError):web._check_token(data+b"!",token,fixture.root,fixture.leaf)
        finally:Timestamp.tearDownClass()
    def test_ocsp_signed_and_tampered(self):
        from cryptography import x509
        from cryptography.x509 import ocsp
        from cryptography.x509.oid import NameOID
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives import hashes,serialization
        now=datetime.now(timezone.utc).replace(microsecond=0)
        ca_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        leaf_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        name=lambda n:x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,n)])
        def cert(subject,issuer,key,issuer_key,ca):
            return x509.CertificateBuilder().subject_name(name(subject)).issuer_name(name(issuer)).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(days=1)).not_valid_after(now+timedelta(days=2)).add_extension(x509.BasicConstraints(ca,None),True).sign(issuer_key,hashes.SHA256())
        root=cert("Root","Root",ca_key,ca_key,True);leaf=cert("TSA","Root",leaf_key,ca_key,False)
        r=ocsp.OCSPResponseBuilder().add_response(leaf,root,hashes.SHA512(),ocsp.OCSPCertStatus.GOOD,now-timedelta(seconds=30),now+timedelta(hours=1),None,None).responder_id(ocsp.OCSPResponderEncoding.HASH,root).sign(ca_key,hashes.SHA256())
        raw=r.public_bytes(serialization.Encoding.DER);rp=root.public_bytes(serialization.Encoding.PEM);lp=leaf.public_bytes(serialization.Encoding.PEM)
        with patch.multiple(tsa,ROOT_PIN=root.fingerprint(hashes.SHA256()).hex(),LEAF_PIN=leaf.fingerprint(hashes.SHA256()).hex()):
            at=datetime.now(timezone.utc).isoformat()
            self.assertEqual(tsa.verify_ocsp(raw,rp,lp,at)["estado"],"bom_na_consulta")
            with self.assertRaises(ValueError):tsa.verify_ocsp(raw[:-1]+bytes([raw[-1]^1]),rp,lp,at)
            with self.assertRaises(ValueError):tsa.verify_ocsp(raw,rp,lp,(now+timedelta(days=3)).isoformat())
if __name__=="__main__":unittest.main()
