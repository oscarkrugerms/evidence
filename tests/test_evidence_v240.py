import hashlib, json, shutil, ssl, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from core import Session, hashfile
from reports import publish
import rfc3161 as tsa
import finalizacao as f
import organized

@unittest.skipUnless(shutil.which("openssl"),"OpenSSL CLI ausente")
class Timestamp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.d=Path(cls.tmp.name)
        def call(*args):
            return subprocess.run(["openssl",*map(str,args)],cwd=cls.d,check=True,capture_output=True).stdout
        cls.call=staticmethod(call)
        call("req","-x509","-newkey","rsa:2048","-nodes","-keyout","root.key","-out","root.pem","-subj","/CN=Test Root","-days","2","-addext","basicConstraints=critical,CA:TRUE","-addext","keyUsage=critical,keyCertSign,cRLSign")
        call("req","-new","-newkey","ec","-pkeyopt","ec_paramgen_curve:secp384r1","-nodes","-subj","/CN=Test TSA","-keyout","tsa.key","-out","tsa.csr")
        (cls.d/"ext").write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=critical,timeStamping\n")
        call("x509","-req","-in","tsa.csr","-CA","root.pem","-CAkey","root.key","-CAcreateserial","-out","tsa.pem","-days","2","-extfile","ext")
        (cls.d/"serial").write_text("01\n")
        (cls.d/"tsa.cnf").write_text("""[tsa]
default_tsa=server
[server]
serial=serial
signer_cert=tsa.pem
certs=root.pem
signer_key=tsa.key
signer_digest=sha512
default_policy=1.2.3.4.1
digests=sha256
accuracy=millisecs:500
clock_precision_digits=3
ordering=no
tsa_name=yes
ess_cert_id_chain=no
ess_cert_id_alg=sha256
""")
        cls.root=(cls.d/"root.pem").read_bytes();cls.leaf=(cls.d/"tsa.pem").read_bytes()
        cls.pins={k:hashlib.sha256(ssl.PEM_cert_to_DER_cert(v.decode())).hexdigest() for k,v in (("ROOT_PIN",cls.root),("LEAF_PIN",cls.leaf))}
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def reply(self,q):
        (self.d/"q.tsq").write_bytes(q)
        return self.call("ts","-reply","-config","tsa.cnf","-queryfile","q.tsq")
    def fake(self,url,data=None):
        if url==tsa.ROOT_URL:return self.root
        if url==tsa.LEAF_URL:return self.leaf
        if url==tsa.URL:return self.reply(data)
        raise AssertionError(url)
    def test_real_token_nonce_digest_and_tamper(self):
        with tempfile.TemporaryDirectory() as td,patch.multiple(tsa,**self.pins),patch("rfc3161.fetch",side_effect=self.fake):
            p=Path(td)/"data";p.write_bytes(b"fictitious evidence")
            r=tsa.stamp(p);self.assertEqual(r["estado"],tsa.READY,r);self.assertEqual(tsa.verify(p),r)
            parts=tsa.read_parts(p)
            other=tsa.run("ts","-query","-sha256","-digest",hashfile(p),"-cert")
            with self.assertRaises(ValueError):tsa.verify_bytes(hashfile(p),{**parts,"requisicao.tsq":other})
            with self.assertRaises(ValueError):tsa.verify_bytes("0"*64,parts)
            with self.assertRaises(ValueError):tsa.verify_bytes(hashfile(p),{**parts,"resposta.tsr":parts["resposta.tsr"][:-1]})
            with self.assertRaises(ValueError):tsa.verify_bytes(hashfile(p),{**parts,"raiz.pem":self.leaf})
            p.write_bytes(b"changed");self.assertNotEqual(tsa.verify(p)["estado"],tsa.READY)
    def test_immediate_and_complement(self):
        with tempfile.TemporaryDirectory() as td,patch.multiple(tsa,**self.pins),patch("rfc3161.fetch",side_effect=self.fake),patch("rfc3161.consult_ocsp",return_value=({"estado":"indisponivel"},None)):
            s=Session.create(td,"prints","Teste","Fictício","",[0,0,100,100],organized=True)
            try:
                s.event("encerramento");publish(s);organized.present(s.root)
                p=f.prepare(s.root,False)
                original=hashfile(p)
                # Real CMS for both signatures (not Windows A1/A3).
                def sign(data,*_):
                    return subprocess.run(["openssl","cms","-sign","-binary","-cades","-md","sha256","-signer",str(self.d/"tsa.pem"),"-inkey",str(self.d/"tsa.key"),"-outform","DER"],input=data,check=True,capture_output=True).stdout
                def check(data,sig):
                    (self.d/"payload").write_bytes(data);(self.d/"sig").write_bytes(sig)
                    self.call("cms","-verify","-binary","-inform","DER","-in","sig","-content","payload","-noverify")
                    return {"assinatura_criptografica":True,"thumbprint":"test","subject":"Fictício","cadeia_windows":False}
                with patch("assinatura.sign",side_effect=sign),patch("assinatura.check",side_effect=check),patch("finalizacao.ots",side_effect=AssertionError("immediate must not submit Bitcoin")) as no_ots,patch("finalizacao.refresh",side_effect=AssertionError("immediate must not wait for Bitcoin")):
                    pdf=f.finalize(s.root,"test",mode="imediato")
                    no_ots.assert_not_called()
                    from pypdf import PdfReader
                    self.assertIn("Emissão imediata",PdfReader(pdf).pages[0].extract_text())
                    self.assertNotIn("Emissão definitiva",PdfReader(pdf).pages[0].extract_text())
                    self.assertEqual(f.verify_final(s.root,pdf)["rfc3161_coleta"]["estado"],tsa.READY)
                    package=json.loads(PdfReader(pdf).attachments["Pacote-evidencias.json"][0])
                    self.assertRegex(package["arquivo"],r"^EvidenciasID[0-9a-f]{16}\.zip$")
                    z=pdf.parent/package["arquivo"]
                    self.assertTrue(z.is_file())
                    self.assertEqual(hashfile(z),package["sha256"])
                    self.assertIn("OK",f.verify_embedded(pdf,archive=z)["arquivos_originais"])
                    import zipfile
                    self.assertEqual(list(pdf.parent.glob("*.zip")),[z])
                    self.assertFalse(list(pdf.parent.glob("Dossie-ID*.zip")))
                    with zipfile.ZipFile(z) as packed:
                        self.assertIn("Relatorio.pdf",packed.namelist())
                        self.assertEqual(packed.read("Relatorio.pdf"),(s.root/"Relatorio.pdf").read_bytes())
                        self.assertFalse(any("assinado" in n.lower() or n.endswith(".zip") for n in packed.namelist()))
                    self.assertEqual(hashfile(z),package["sha256"])
                    self.assertIn(package["sha256"],PdfReader(pdf).pages[0].extract_text().replace("\n",""))
                    body=" ".join(" ".join(pg.extract_text().split()) for pg in PdfReader(pdf).pages)
                    self.assertIn("Os arquivos originais da coleta encontram-se reunidos no pacote eletrônico",body)
                    self.assertIn(package["arquivo"],body)
                    self.assertFalse((pdf.parent/"Relatorio-consulta.html").exists())
                    self.assertFalse((pdf.parent/"Relatorio.html").exists())
                    self.assertEqual(pdf.name,"Relatorio-assinado.pdf")
                    saved=next(x for x in f.location(s.root).glob("Emissao-*/Relatorio-consulta.html") if package["arquivo"] in x.read_text(encoding="utf-8"))
                    self.assertEqual(saved.read_bytes(),PdfReader(pdf).attachments["Relatorio-consulta.html"][0])
                    metadata=PdfReader(pdf).metadata
                    self.assertEqual(metadata.author,"Fictício")
                    self.assertEqual(metadata.producer,"Evidence "+__import__("core").VERSION)
                    self.assertEqual(metadata["/EvidenceSession"],s.root.name)
                    self.assertIn("OK",organized.verify_presentation(organized.outer(s.root)))
                    before=hashfile(pdf)
                # Synthetic Bitcoin status; real timestamp and CMS are retained.
                results=f.immediate_results(s.root);proof=p.with_suffix(".json.ots");proof.write_bytes(b"synthetic")
                results[f.KEY].update(estado=f.READY,sha256_ots=hashfile(proof),altura=1,confirmacoes=6,bloco="a"*64,horario_bloco_utc="2026-12-18")
                with patch("assinatura.sign",side_effect=sign),patch("assinatura.check",side_effect=check),patch("finalizacao.ots",return_value={"estado":"nao_confirmado"}),patch("finalizacao.refresh",return_value=results):
                    pdf2=f.finalize(s.root,"test",mode="bitcoin")
                    from pypdf import PdfReader
                    data=json.loads(PdfReader(pdf2).attachments["Emissao-contexto.json"][0])
                    self.assertIn(before,data["emissoes_anteriores"].values())
                    package2=json.loads(PdfReader(pdf2).attachments["Pacote-evidencias.json"][0])
                    self.assertNotEqual(package["arquivo"],package2["arquivo"])
                    self.assertEqual(hashfile(z),package["sha256"])
                    self.assertIn("OK",f.verify_embedded(pdf2,archive=pdf2.parent/package2["arquivo"])["arquivos_originais"])
                    self.assertEqual(hashfile(pdf),before);self.assertEqual(hashfile(p),original)
                    self.assertEqual(f.verify_final(s.root,pdf2)["rfc3161_coleta"]["estado"],tsa.READY)
            finally:s.close()
    def test_recovered_mp4_emission(self):
        # A crash between media publication and journal registration. The bytes
        # are preserved, but the report must not assert normal continuity.
        with tempfile.TemporaryDirectory() as td,patch.multiple(tsa,**self.pins),patch("rfc3161.fetch",side_effect=self.fake),patch("rfc3161.consult_ocsp",return_value=({"estado":"indisponivel"},None)),patch("rfc3161.consult_crl",return_value=({"estado":"indisponivel"},None)):
            s=Session.create(td,"hibrido","Teste","Fictício","",[0,0,100,100],organized=True)
            root=s.root;v=root/"Video/Gravacao-consolidada.mp4";v.write_bytes(b"recovered media bytes")
            s.close();s=Session.recover(root)
            try:publish(s);organized.present(root)
            finally:s.close()
            def sign(data,*_):
                return subprocess.run(["openssl","cms","-sign","-binary","-cades","-md","sha256","-signer",str(self.d/"tsa.pem"),"-inkey",str(self.d/"tsa.key"),"-outform","DER"],input=data,check=True,capture_output=True).stdout
            def check(data,sig):
                (self.d/"payload").write_bytes(data);(self.d/"sig").write_bytes(sig)
                self.call("cms","-verify","-binary","-inform","DER","-in","sig","-content","payload","-noverify")
                return {"assinatura_criptografica":True,"thumbprint":"test","subject":"Fictício","cadeia_windows":False}
            with patch("assinatura.sign",side_effect=sign),patch("assinatura.check",side_effect=check):
                pdf=f.finalize(root,"test",mode="imediato")
            from pypdf import PdfReader
            import zipfile
            rd=PdfReader(pdf);body=" ".join(" ".join(p.extract_text().split()) for p in rd.pages)
            self.assertIn("continuidade não confirmada",body)
            self.assertIn(hashfile(v),body)
            package=json.loads(rd.attachments["Pacote-evidencias.json"][0]);z=pdf.parent/package["arquivo"]
            self.assertFalse((pdf.parent/"Gravacao.mp4").exists())
            with zipfile.ZipFile(z) as packed:
                self.assertEqual(packed.read("Video/Gravacao-consolidada.mp4"),v.read_bytes())
                self.assertIn("Certificacao/Compromisso-coleta.json.p7s",packed.namelist())
            self.assertIn("OK",f.verify_embedded(pdf,archive=z)["arquivos_originais"])

    def test_real_crl_signed_and_tamper(self):
        with patch.multiple(tsa,**self.pins):
            index=self.d/"crl-index.txt";index.write_text("")
            (self.d/"crl-number").write_text("01\n")
            (self.d/"crl.cnf").write_text("""[ca]
default_ca=CA_default
[CA_default]
database=crl-index.txt
crlnumber=crl-number
certificate=root.pem
private_key=root.key
default_md=sha256
default_crl_days=1
""")
            raw=self.call("ca","-gencrl","-config","crl.cnf","-out","crl.pem") or (self.d/"crl.pem").read_bytes()
            result=tsa.verify_crl(raw,self.root,self.leaf)
            self.assertEqual(result["estado"],"sem_revogacao_na_crl")
            with self.assertRaises(ValueError):tsa.verify_crl(raw[:-30],self.root,self.leaf)
