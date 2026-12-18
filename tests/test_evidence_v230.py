import io, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from core import Session, hashfile
from reports import publish
import finalizacao as f
import updates

class Updates(unittest.TestCase):
    def test_order_and_channel(self):
        entries=[{"tag_name":tag,"draft":draft,"prerelease":pre,"html_url":"https://example.invalid"} for tag,draft,pre in [
            ("v2.10.0",False,True),("v2.4.0",False,False),("v2.9.0",True,False),("v2.2.1",False,False),("v2.300.0/evil",False,False)]]
        r=updates.select_release(entries,"2.3.0")
        self.assertEqual(r["versao"],"2.4.0")
        self.assertEqual(r["url"],updates.RELEASES+"/tag/v2.4.0")
        self.assertEqual(updates.select_release(entries,"2.3.0",True)["versao"],"2.10.0")
        self.assertIsNone(updates.select_release(entries,"2.10.0",True))
    def test_invalid(self):
        with self.assertRaises(ValueError):updates.select_release({},"2.3.0")
        self.assertIsNone(updates.version("v2.3.0-beta"))
    def test_fetch(self):
        class Response(io.BytesIO):
            def geturl(self):return updates.API
        r=updates.check(fetch=lambda request,timeout:Response(b'[{"tag_name":"v99.0.0","draft":false,"prerelease":false}]'))
        self.assertEqual(r["versao"],"99.0.0")
        class Redirect(Response):
            def geturl(self):return "https://example.invalid"
        with self.assertRaises(ValueError):updates.check(fetch=lambda request,timeout:Redirect(b'[]'))

class Progress(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.s=Session.create(self.t.name,"prints","Ficticio","Operador","",[0,0,100,100])
        self.s.event("encerramento");publish(self.s)
        self.root=self.s.root
    def tearDown(self):self.s.close();self.t.cleanup()
    def test_states_and_immutable(self):
        self.assertEqual(f.collection_progress(self.root)["estado"],"sem_compromisso")
        p=f.prepare(self.root,False);h=hashfile(p)
        self.assertIn("Nenhum comprovante",f.status(self.root))
        proof=p.with_suffix(".json.ots");proof.write_bytes(b"synthetic")
        r={"sha256":h,"sha256_ots":hashfile(proof)}
        key="Finalizacao/Compromisso-coleta.json"
        with patch("finalizacao.latest",return_value={key:{**r,"estado":"aguardando_bloco"}}):
            self.assertIn("aguardando inclusão",f.status(self.root))
        with patch("finalizacao.latest",return_value={key:{**r,"estado":"aguardando_profundidade","confirmacoes":3}}):
            self.assertIn("3/6",f.status(self.root))
        with patch("finalizacao.latest",return_value={key:{**r,"estado":f.READY}}):
            self.assertEqual(f.collection_progress(self.root)["estado"],f.READY)
            proof.write_bytes(b"modified")
            self.assertNotEqual(f.collection_progress(self.root)["estado"],f.READY)
        self.assertEqual(hashfile(p),h)
    def test_missing_and_diagnostics(self):
        f.prepare(self.root,False)
        key="Finalizacao/Compromisso-coleta.json"
        with patch("finalizacao.latest",return_value={key:{"estado":"sem_comprovante","operacoes":[{"resultado":{"estado":"erro","detalhe":"timeout"}}]}}):
            r=f.collection_progress(self.root)
            self.assertEqual(r["estado"],"sem_comprovante");self.assertIn("timeout",r["detalhes"])
