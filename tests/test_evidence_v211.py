import unittest,tempfile, json
from pathlib import Path
from core import Session,hashfile,manifest,verify,export_zip,canonical
from reports import publish
from temporal import final_seal,supplement
from organized import outer,original,present,verify_presentation
class Organization(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.s=Session.create(self.t.name,"prints","Teste","Teste","", (0,0,100,100),organized=True)
        self.r=self.s.root;self.f=outer(self.r)
    def tearDown(self):self.s.close();self.t.cleanup()
    def finish(self):
        self.s.event("encerramento");publish(self.s)
    def test_one_folder_and_audit(self):
        self.finish();h=hashfile(self.r/"SHA256SUMS.txt");export_zip(self.r)
        seal=final_seal(self.r);present(self.r,seal)
        self.assertEqual(list(Path(self.t.name).iterdir()),[self.f])
        self.assertEqual({x.name for x in self.f.iterdir()},{"Auditoria","Relatorio.pdf"})
        self.assertEqual(original(self.f),self.r);self.assertEqual(h,hashfile(self.r/"SHA256SUMS.txt"))
        self.assertIn("OK",verify_presentation(self.f))
    def test_html_refs(self):
        from PIL import Image
        import io
        b=io.BytesIO();Image.new("RGB",(30,30)).save(b,format="PNG")
        self.s.capture(b.getvalue(),papel="principal",dimensoes_px=[30,30]);self.finish()
        present(self.r)
        self.assertFalse((self.f/"Relatorio.html").exists())
        from organized import html_copy
        (self.f/"Relatorio.html").write_bytes(html_copy(self.r))
        self.assertIn("OK",verify_presentation(self.f))
        self.assertIn("Auditoria/"+self.r.name+"/Capturas/",(self.f/"Relatorio.html").read_text(encoding="utf-8"))
        self.assertIn('src="Capturas/',(self.r/"Relatorio.html").read_text(encoding="utf-8"))
    def test_signed_copy_and_no_overwrite(self):
        self.finish()
        seal=final_seal(self.r)
        pdf=seal/"Relatorio-assinado.pdf";pdf.write_bytes(b"sample signed bytes")
        m=seal/"Manifesto.json";d=json.loads(m.read_bytes());d["arquivos_suplementares"][pdf.name]=hashfile(pdf);m.write_text(canonical(d),encoding="utf-8")
        present(self.r,seal)
        self.assertEqual((self.f/pdf.name).read_bytes(),pdf.read_bytes())
        self.assertFalse((self.f/"Relatorio.pdf").exists())
        self.assertIn("OK",verify_presentation(self.f))
        (self.f/pdf.name).write_bytes(b"changed")
        with self.assertRaises(ValueError):verify_presentation(self.f)
        present(self.r,seal);self.assertEqual((self.f/pdf.name).read_bytes(),b"changed")
    def test_missing_copy(self):
        self.finish();present(self.r);(self.f/"Relatorio.pdf").unlink()
        with self.assertRaises(ValueError):verify_presentation(self.f)

    def test_clean_exact_legacy_copies_only(self):
        from organized import clean_verified_copies,html_copy
        self.finish();present(self.r)
        (self.f/"Relatorio.html").write_bytes(html_copy(self.r))
        (self.f/"Relatorio (2).html").write_bytes(b"user-modified")
        h=hashfile(self.r/"SHA256SUMS.txt")
        self.assertEqual(set(clean_verified_copies(self.r)),{"Relatorio.html","Relatorio.pdf"})
        self.assertEqual((self.f/"Relatorio (2).html").read_bytes(),b"user-modified")
        self.assertEqual(hashfile(self.r/"SHA256SUMS.txt"),h)
