import io, tempfile, unittest, subprocess, shutil, os, json
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from pypdf import PdfReader
from core import Session, hashfile, verify
from reports import publish
import blockchain as bc
import finalizacao as f
import organized
GENESIS=("01000000"+"00"*32+"3ba3edfd7a7b12b27ac72c3e67768f617fc81bc3888a51323a9fb8aa4b1e5e4a"+"29ab5f49ffff001d1dac2b7c")
BLOCK="000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f"
ROOT=GENESIS[72:136]
class Proof(unittest.TestCase):
    def test_header(self):
        self.assertIn("2009-01-03",bc.inspect_header(GENESIS,BLOCK,ROOT))
        for raw,h,r in [(GENESIS,BLOCK,"0"*64),(GENESIS[:-2]+"00",BLOCK,ROOT),(GENESIS,"0"*64,ROOT)]:
            with self.assertRaises(ValueError):bc.inspect_header(raw,h,r)
    def test_crosscheck_and_digest(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)/"data";d.write_bytes(b"test");p=d.with_suffix(".ots");p.write_bytes(b"stub")
            def parser(_):return {"sha256":hashfile(d),"caminhos":[{"altura":0,"raiz":ROOT}]}
            def fetch(base,route):return "10" if route.endswith("tip/height") else GENESIS if route.endswith("header") else BLOCK
            # synthetic proof-path input, real genesis header; no live network.
            self.assertEqual(bc.verify_proof(d,p,fetch,parser)["estado"],f.READY)
            def shallow(base,route):return "2" if route.endswith("tip/height") else fetch(base,route)
            self.assertEqual(bc.verify_proof(d,p,shallow,parser)["estado"],"aguardando_profundidade")
            def fail(base,route):
                if base==bc.SOURCES[1]:raise OSError("offline")
                return fetch(base,route)
            self.assertNotEqual(bc.verify_proof(d,p,fail,parser)["estado"],f.READY)
            self.assertEqual(bc.verify_proof(d,p,fetch,lambda _:{"sha256":"bad","caminhos":[]})["estado"],"prova_invalida_ou_indisponivel")
    def test_real_ots_parser_when_installed(self):
        try:import opentimestamps
        except ImportError:self.skipTest("Cliente OTS não disponível no executor")
        from ots_windows import setup_windows
        setup_windows()
        from opentimestamps.core.timestamp import Timestamp,DetachedTimestampFile
        from opentimestamps.core.notary import BitcoinBlockHeaderAttestation
        from opentimestamps.core.op import OpSHA256
        from opentimestamps.core.serialize import StreamSerializationContext
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"proof.ots";stamp=Timestamp(bytes.fromhex(ROOT));stamp.attestations.add(BitcoinBlockHeaderAttestation(0))
            with p.open("wb") as out:DetachedTimestampFile(OpSHA256(),stamp).serialize(StreamSerializationContext(out))
            r=bc.parsed(p);self.assertEqual(r["sha256"],ROOT);self.assertEqual(r["caminhos"],[{"altura":0,"raiz":ROOT}])
class Workflow(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.dir=Path(self.t.name)
        self.s=Session.create(self.dir,"prints","Fictício","Teste","", [0,0,300,200],organized=True)
        self.r=self.s.root
        im=io.BytesIO();Image.new("RGB",(300,200),"white").save(im,format="PNG")
        self.s.capture(im.getvalue(),papel="principal",dimensoes_px=[300,200])
        self.s.event("fim_coleta");self.s.event("selagem_planejada",ots=True,assinatura=True,ntp=True)
        self.s.event("encerramento");publish(self.s);organized.present(self.r)
    def tearDown(self):self.s.close();self.t.cleanup()
    def test_commit_immutable_and_pending(self):
        p=f.prepare(self.r,False);h=hashfile(p)
        self.assertEqual(p,f.prepare(self.r,False));self.assertEqual(hashfile(p),h)
        with patch("finalizacao.refresh",return_value={"Finalizacao/Compromisso-coleta.json":{"estado":"aguardando_bloco"}}):
            with self.assertRaises(ValueError):f.finalize(self.r,"abc",mode="bitcoin")
    @unittest.skipUnless(shutil.which("openssl"),"OpenSSL ausente")
    def test_final_pdf_signed_and_attachments(self):
        commit=f.prepare(self.r,False);proof=commit.with_suffix(".json.ots");proof.write_bytes(b"mock only")
        results={"Finalizacao/Compromisso-coleta.json":{"estado":f.READY,"sha256":hashfile(commit),"sha256_ots":hashfile(proof),"altura":0,"bloco":BLOCK,"horario_bloco_utc":"2009-01-03","confirmacoes":6}}
        key=self.dir/"key.pem";cert=self.dir/"cert.pem"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-keyout",str(key),"-out",str(cert),"-nodes","-subj","/CN=Teste","-days","1"],check=True,capture_output=True)
        def sign(data,*_):
            return subprocess.run(["openssl","cms","-sign","-binary","-cades","-md","sha256","-signer",str(cert),"-inkey",str(key),"-outform","DER"],input=data,check=True,capture_output=True).stdout
        def check(data,sig):
            a=self.dir/"data";b=self.dir/"sig";a.write_bytes(data);b.write_bytes(sig)
            subprocess.run(["openssl","cms","-verify","-binary","-inform","DER","-in",str(b),"-content",str(a),"-noverify","-out",os.devnull],capture_output=True,check=True)
            return {"assinatura_criptografica":True,"thumbprint":"test","subject":"Teste","issuer":"Teste","serial":"01","cadeia_windows":False}
        original=hashfile(self.r/"SHA256SUMS.txt")
        with patch("finalizacao.refresh",return_value=results),patch("assinatura.sign",side_effect=sign),patch("assinatura.check",side_effect=check),patch("finalizacao.ots",return_value={"estado":"nao_confirmado"}):
            pdf=f.finalize(self.r,"test",mode="bitcoin")
            rd=PdfReader(pdf);self.assertGreater(len(rd.pages),2)
            self.assertIn("Eventos.jsonl",rd.attachments)
            self.assertIn("Finalizacao__Compromisso-coleta.json.ots",rd.attachments)
            self.assertTrue(f.verify_final(self.r,pdf)["assinatura"]["assinatura_criptografica"])
            self.assertEqual(hashfile(self.r/"SHA256SUMS.txt"),original)
            self.assertIn("OK",organized.verify_presentation(organized.outer(self.r)))
            self.assertFalse((organized.outer(self.r)/"Relatorio.pdf").exists())
            if os.environ.get("EVIDENCE_TEST_SAMPLE"):shutil.copyfile(pdf,os.environ["EVIDENCE_TEST_SAMPLE"])
