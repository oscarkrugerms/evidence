import unittest,tempfile,hashlib,json
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from core import Session,hashfile
import editorial
from reports import publish
from pypdf import PdfReader

class Editorial(unittest.TestCase):
    def test_originals_and_limit(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/"Capturas").mkdir()
            original=b"mock original";p=root/"Capturas"/"a.png";p.write_bytes(original)
            event={"tipo":"captura","seq":2,"dados":{"arquivo":"Capturas/a.png","sha256":hashfile(p)}}
            attachments={};m,o=editorial.embed_images(root,[event],attachments)
            self.assertEqual(len(m),1);self.assertFalse(o)
            self.assertEqual(editorial.verify_images(attachments,{"Capturas/a.png":hashfile(p)},{"capturas_incorporadas":m},attachments.__getitem__),1)
            attachments[m["Capturas/a.png"]]=b"changed"
            with self.assertRaises(ValueError):editorial.verify_images(attachments,{"Capturas/a.png":hashfile(p)},{"capturas_incorporadas":m},attachments.__getitem__)
            self.assertEqual(editorial.embed_images(root,[event],{},limit=1),({},["Capturas/a.png"]))
    def test_no_overclaim(self):
        self.assertEqual(editorial.signer_name({"subject":"CN=Pessoa Ficticia:12345678901, OU=Teste"}),"Pessoa Ficticia")
        ev=[{"tipo":"inicio","local":"2026-12-18T10:00:00-04:00"}]
        r=editorial.summary(ev,{editorial.KEY:{"rfc3161":{"estado":"erro"}}},{"subject":"Teste"}, {}, [],"imediato")
        self.assertEqual(r["tsa_ok"],0);self.assertFalse(r["bitcoin"])
        self.assertNotIn(editorial.OTS,[u for _,u in r["links"]])
    def test_cover_and_html_no_empty_observation_page(self):
        with tempfile.TemporaryDirectory() as td:
            s=Session.create(td,"prints","Ficticio","Operador","Teste editorial",[0,0,100,100])
            try:
                s.event("encerramento");publish(s)
                out=Path(td)/"final.pdf";html=Path(td)/"final.html"
                result=editorial.summary(s.events,{editorial.KEY:{"rfc3161":{"estado":"verificado_rfc3161","gen_time_utc":"2026-12-18T22:00:00+00:00"}}},{"subject":"CN=Teste:12345678900"}, {}, [],"imediato")
                publish(s,pdf_only=out,final_fields=[("Teste","OK")],emission_mode="imediato",executive=result,html_path=html)
                rd=PdfReader(out);t=rd.pages[0].extract_text()
                self.assertIn("Integridade dos registros conferida",t);self.assertIn("Emissão imediata",t)
                self.assertNotIn("12345678900",t);self.assertNotIn("Nenhuma observação", "\n".join(p.extract_text() for p in rd.pages))
                self.assertIn("Cópia de consulta",html.read_text(encoding="utf-8"))
                self.assertIn(editorial.FREETSA,html.read_text(encoding="utf-8"))
            finally:s.close()

    def test_signed_zip_reference(self):
        from core import manifest,export_zip
        from finalizacao import verify_pair
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/"dossier";root.mkdir();(root/"a.txt").write_text("original")
            manifest(root);z=export_zip(root,Path(td)/"Evidencias.zip")
            package={"bytes":z.stat().st_size,"sha256":hashfile(z)}
            self.assertIn("OK",verify_pair(z,package,(root/"SHA256SUMS.txt").read_bytes()))
            with z.open("ab") as f:f.write(b"change")
            with self.assertRaises(ValueError):verify_pair(z,package,(root/"SHA256SUMS.txt").read_bytes())

    def test_narrative_conditions(self):
        good={"tsa_ok":2,"tsa_total":3,"bitcoin":False,"signatario":"Fictício","package":{"arquivo":editorial.new_package_name()}}
        ev=[{"tipo":"inicio"},{"tipo":"captura"},{"tipo":"encerramento"}]
        body=" ".join(t for _,t in editorial.narrative(good,ev,[]))
        self.assertIn("adquiridas durante sessão",body)
        self.assertIn("3 compromissos",body)
        self.assertIn("2 tiveram",body)
        self.assertIn(good["package"]["arquivo"],body)
        self.assertNotIn("Bitcoin",body)
        recovered=" ".join(t for _,t in editorial.narrative({**good,"tsa_ok":0,"bitcoin":True},[{"tipo":"encerramento_recuperado"}],[]))
        self.assertIn("recuperada após interrupção",recovered)
        self.assertIn("OpenTimestamps",recovered)
        self.assertNotIn("FreeTSA",recovered)
        html=" ".join(t for _,t in editorial.narrative(good,ev,[],html=True))
        self.assertIn("O relatório PDF correspondente encontra-se assinado",html)
        self.assertNotIn("este documento assinado",html)
    def test_random_name_and_legacy_compatibility(self):
        names={editorial.new_package_name() for _ in range(100)}
        self.assertEqual(len(names),100)
        self.assertTrue(all(editorial.valid_package_name(n) for n in names))
        self.assertTrue(editorial.valid_package_name("Evidencias.zip"))
        for name in ("../Evidencias.zip","EvidenciasID123.zip","EvidenciasID"+"a"*16+".ZIP",None):
            self.assertFalse(editorial.valid_package_name(name))
        from organized import put
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/next(iter(names));p.write_bytes(b"previous")
            with self.assertRaises(FileExistsError):put(p,data=b"new",exact=True)
            self.assertEqual(p.read_bytes(),b"previous")

    def test_crl_windows_legacy(self):
        from rfc3161 import equivalent_crl
        current={"estado":"sem_revogacao_na_crl","periodo_crl":"lastUpdate=a\nnextUpdate=b","sha256_crl":"abc"}
        legacy={**current,"periodo_crl":"lastUpdate=a\r\nnextUpdate=b"}
        self.assertTrue(equivalent_crl(current,legacy))
        for field in ("estado","sha256_crl","periodo_crl"):
            self.assertFalse(equivalent_crl(current,{**legacy,field:"tampered"}))
    def test_auto_emission_modes_and_cancel(self):
        from finalizacao import after_collection
        from unittest.mock import Mock
        runner=lambda fn:fn()
        root=Path("dossier")
        with patch("finalizacao.prepare") as prep,patch("finalizacao.finalize",return_value=Path("signed.pdf")) as final:
            choose=Mock(return_value="thumb")
            r=after_collection(root,True,False,True,choose,runner)
            self.assertEqual(r["estado"],"emitido")
            final.assert_called_once_with(root,"thumb",mode="imediato")
            prep.assert_called_once_with(root,True,bitcoin=False,tsa_enabled=True)
            final.reset_mock()
            self.assertEqual(after_collection(root,True,True,True,lambda:"",runner)["estado"],"adiado")
            final.assert_not_called()
            choose.reset_mock()
            self.assertEqual(after_collection(root,True,False,False,choose,runner)["estado"],"preservado")
            self.assertEqual(after_collection(root,False,True,True,choose,runner)["estado"],"preservado")
            choose.assert_not_called()
            final.assert_not_called()
            with patch("finalizacao.finalize",side_effect=ValueError("indisponível")):
                with self.assertRaises(ValueError):after_collection(root,True,False,True,lambda:"thumb",runner)
