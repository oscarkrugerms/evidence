import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from core import Session,hashfile
from reports import publish
from presentation import tsa_timing
import finalizacao as f
import temporal
from launcher import icon

class Timing(unittest.TestCase):
    def test_local_and_utc_delayed(self):
        r=tsa_timing("2026-12-18T22:09:59.477+00:00","2026-12-18T17:29:53-04:00")
        self.assertEqual(r["local"],"2026-12-18T18:09:59.477-04:00")
        self.assertEqual(r["intervalo_s"],2406.477)
        self.assertIn("posterior",r["classificacao"])
    def test_near_and_inconsistent(self):
        self.assertIn("próxima",tsa_timing("2026-12-18T22:10:00Z","2026-12-18T18:09:30-04:00")["classificacao"])
        self.assertIn("anterior",tsa_timing("2026-12-18T22:09:00Z","2026-12-18T18:09:30-04:00")["classificacao"])
        self.assertIsNone(tsa_timing("2026-12-18T22:09:00Z", "2026-12-18T18:09:30")["intervalo_s"])
    def test_icon(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"Evidence.ico";icon(p)
            with Image.open(p) as im:self.assertTrue({(16,16),(32,32),(256,256)}<=im.ico.sizes())

class OptionalBitcoin(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.s=Session.create(self.tmp.name,"prints","Ficticio","Teste","",[0,0,100,100])
        self.s.event("selagem_planejada",ots=False,rfc3161=True)
        self.s.event("encerramento");publish(self.s)
    def tearDown(self):self.s.close();self.tmp.cleanup()
    def test_prepare_and_update_without_bitcoin(self):
        with patch("finalizacao.tsa.stamp",return_value={"estado":"erro"}),patch("finalizacao.ots",side_effect=AssertionError("Bitcoin não autorizado")) as ots,patch("finalizacao.verify_proof",side_effect=AssertionError("Bitcoin não autorizado")) as verify:
            p=f.prepare(self.s.root,True);h=hashfile(p)
            r=f.refresh(self.s.root,True)
            self.assertEqual(r[f.KEY]["estado"],"nao_solicitado")
            self.assertEqual(hashfile(p),h);ots.assert_not_called();verify.assert_not_called()
    def test_preserve_prior_bitcoin_result(self):
        p=f.prepare(self.s.root,False);proof=p.with_suffix(".json.ots");proof.write_bytes(b"synthetic")
        prior={f.KEY:{"estado":f.READY,"sha256":hashfile(p),"sha256_ots":hashfile(proof)}}
        with patch("finalizacao.latest",return_value=prior),patch("finalizacao.tsa.stamp",return_value={"estado":"erro"}),patch("finalizacao.ots",side_effect=AssertionError("Bitcoin não autorizado")):
            self.assertEqual(f.refresh(self.s.root,True,bitcoin=False)[f.KEY]["estado"],f.READY)
    def test_mark_freetsa_independent(self):
        p=Path(self.tmp.name)/"marca.json";p.write_bytes(b"{}")
        with patch("rfc3161.stamp",return_value={"estado":"verificado_rfc3161"}) as t,patch("temporal.ots",side_effect=AssertionError("Bitcoin não autorizado")):
            temporal.run_mark(p,False,False,True);t.assert_called_once_with(p)
            d=json.loads(p.with_suffix(".resultado.json").read_bytes())
            self.assertEqual(d["rfc3161"]["estado"],"verificado_rfc3161");self.assertEqual(d["ots"]["estado"],"desativado")
