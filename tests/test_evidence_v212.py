import ctypes,ctypes.util, tempfile, unittest, json, os
from pathlib import Path
from unittest.mock import patch,MagicMock
from core import Session, hashfile
from reports import publish,temporal_fields
from temporal import Anchors,final_seal,upgrade,ots,supplement
import ots_windows
class WindowsOTS(unittest.TestCase):
    def test_candidate_only_interpreter(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"DLLs").mkdir();lib=p/"DLLs"/"libcrypto-3.dll";lib.touch()
            self.assertEqual(list(ots_windows.crypto_candidates(p)),[lib.resolve()])
    def test_find_redirect_isolated(self):
        original=ctypes.util.find_library
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"libcrypto-3.dll";path.touch()
            with patch("ots_windows.os.name","nt"),patch("ots_windows.crypto_candidates",return_value=iter([path])),patch("ots_windows.usable_lib",return_value=True):
                # Path is already constructed; no WindowsPath on Linux.
                try:
                    self.assertEqual(ots_windows.setup_windows(),path)
                    self.assertEqual(ctypes.util.find_library("ssl"),str(path))
                    self.assertEqual(ctypes.util.find_library("libcrypto"),str(path))
                finally:ctypes.util.find_library=original
    def test_real_crypto_probe(self):
        lib=(next((p for p in ots_windows.crypto_candidates() if ots_windows.usable_lib(p)),None)
             if os.name=="nt" else ctypes.util.find_library("crypto"))
        if not lib:self.skipTest("libcrypto ausente")
        self.assertTrue(ots_windows.usable_lib(lib))
    def test_success_requires_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"documento.json";p.write_text("{}",encoding="utf-8")
            result=MagicMock(returncode=0,stdout="",stderr="")
            with patch("temporal.subprocess.run",return_value=result) as proc:
                self.assertEqual(ots("stamp",p)["estado"],"nao_confirmado")
                self.assertIn("ots_windows.py",proc.call_args.args[0][1])
                p.with_suffix(".json.ots").write_bytes(b"test receipt")
                self.assertEqual(ots("stamp",p)["estado"],"solicitado_nao_verificado")
class Reports(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.s=Session.create(self.t.name,"prints","teste","operador","",[0,0,100,100],organized=True)
        self.root=self.s.root
    def tearDown(self):self.s.close();self.t.cleanup()
    def test_report_ntp_pending_and_no_old_warning(self):
        with patch("temporal.ntp_all",return_value=[{"servidor":"teste","offset_ms":-1380}]),patch("temporal.ots",return_value={"estado":"nao_confirmado"}):
            a=Anchors(self.root,True,True);a.mark(self.s,"inicio")
            self.s.event("fim_coleta");a.mark(self.s,"fim");a.close()
        self.s.event("selagem_planejada",assinatura=True,ots=True,ntp=True)
        self.s.event("encerramento");publish(self.s)
        h=(self.root/"Relatorio.html").read_text(encoding="utf-8")
        self.assertIn("-1.380 s",h);self.assertIn("0/2 comprovante",h)
        self.assertIn("Solicitada; confira a assinatura",h)
        self.assertNotIn("Coleta local:",h);self.assertIn("Metodologia e verificação",h)
        self.assertIn("Selo final",h)
    def test_offline_report(self):
        self.s.event("encerramento");publish(self.s)
        h=(self.root/"Relatorio.html").read_text(encoding="utf-8")
        self.assertIn("Sem respostas externas",h)
        self.assertIn("Não solicitada",h)
    def test_retry_does_not_modify_prior_commitment(self):
        self.s.event("encerramento");publish(self.s);seal=final_seal(self.root)
        p=seal/"Compromisso.json";before=hashfile(p);manifest=hashfile(self.root/"SHA256SUMS.txt")
        def fake(action,path):
            if action=="stamp":path.with_suffix(path.suffix+".ots").write_bytes(b"new receipt")
            return {"estado":"solicitado_nao_verificado"}
        with patch("temporal.ots",side_effect=fake):result=upgrade(self.root)
        self.assertIn("nova_solicitacao_em",result[str(p.relative_to(supplement(self.root)))])
        self.assertEqual(hashfile(p),before);self.assertEqual(hashfile(self.root/"SHA256SUMS.txt"),manifest)
