import io,json,shutil,subprocess,tempfile,unittest,zipfile
from pathlib import Path
from PIL import Image
from core import Session,verify,export_zip,parse_log,manifest,atomic,hashfile,canonical,digest
from reports import publish
from recording import commands,probe_video
def png():
    f=io.BytesIO();Image.new("RGB",(800,600),"white").save(f,"PNG");return f.getvalue()
class Sessions(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.parent=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def create(self,mode="prints"):return Session.create(self.parent,mode,"Caso 01","Oscar","Teste <script> & relatório",[0,0,800,600])
    def finalized(self):
        s=self.create();s.capture(png(),metodo="TESTE");s.event("observacao",texto="Teste");s.event("encerramento");publish(s);s.close();return s.root
    def test_session(self):
        root=self.finalized();self.assertIn("OK",verify(root));self.assertTrue((root/"Relatorio.pdf").read_bytes().startswith(b"%PDF"));self.assertIn("&lt;script&gt;",(root/"Relatorio.html").read_text(encoding="utf-8"));self.assertIn("OK",verify(export_zip(root)))
    def test_no_overwrite_zip(self):
        r=self.finalized();a=export_zip(r);b=export_zip(r);self.assertNotEqual(a,b);self.assertEqual(hashfile(a),hashfile(b))
    def test_tamper(self):
        r=self.finalized();(r/"Relatorio.html").write_text("alterado",encoding="utf-8")
        with self.assertRaises(ValueError):verify(r)
    def test_extra(self):
        r=self.finalized();(r/"extra").touch()
        with self.assertRaises(ValueError):verify(r)
    def test_chain_even_if_manifest_recomputed(self):
        r=self.finalized();p=r/"Eventos.jsonl";p.write_bytes(p.read_bytes().replace(b"observacao",b"observacax"));manifest(r)
        with self.assertRaises(ValueError):verify(r)
    def test_artifact_even_if_manifest_recomputed(self):
        r=self.finalized();next((r/"Capturas").glob("*.png")).write_bytes(png()+b"x");manifest(r)
        with self.assertRaises(ValueError):verify(r)
    def test_recovery(self):
        s=self.create("video");(s.root/"Video"/"Segmento-000000.mkv").write_bytes(b"partial");s.close()
        r=Session.recover(s.root);self.assertIn("interrupcao",[e["tipo"] for e in r.events]);self.assertIn("artefato_recuperado",[e["tipo"] for e in r.events]);publish(r);r.close();self.assertIn("OK",verify(r.root))
    def test_torn_log(self):
        s=self.create();s.capture(png());s.close()
        with (s.root/"Eventos.jsonl").open("ab") as f:f.write(b'{"payload":')
        r=Session.recover(s.root);self.assertIn("diario_parcial",[e["tipo"] for e in r.events]);publish(r);r.close();self.assertIn("OK",verify(r.root))
    def test_recovery_refuses_tampered(self):
        s=self.create();s.capture(png());s.close();next((s.root/"Capturas").glob("*.png")).write_bytes(b"alterado")
        with self.assertRaises(ValueError):Session.recover(s.root)
    def test_lock(self):
        s=self.create()
        try:
            with self.assertRaises(OSError):Session.recover(s.root)
        finally:s.close()
    def test_zip_duplicate(self):
        p=self.parent/"bad.zip"
        with zipfile.ZipFile(p,"w") as z:z.writestr("SHA256SUMS.txt","");z.writestr("../x","")
        with self.assertRaises(ValueError):verify(p)
    def test_legacy(self):
        r=self.parent/"legacy";r.mkdir();(r/"Captura.png").write_bytes(png());manifest(r);self.assertIn("anterior",verify(r))
    def test_command(self):
        c=commands("ffmpeg",(-1920,0,3840,1080),platform_name="nt");self.assertIn("gdigrab",c);self.assertIn("-1920",c);self.assertIn("-an",c);self.assertIn("Video/Segmento-%06d.mkv",c)
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg não disponível no PATH")
    def test_real_segments(self):
        s=self.create("hibrido")
        try:
            subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-f","lavfi","-i","color=c=blue:s=320x240:r=10","-t","3","-c:v","libx264","-g","10","-f","segment","-segment_time","1","-reset_timestamps","1",str(s.root/"Video/Segmento-%06d.mkv")],check=True,timeout=30)
            ps=list((s.root/"Video").glob("*.mkv"));self.assertGreaterEqual(len(ps),2)
            for p in ps:
                info=probe_video("ffprobe",p);self.assertTrue(info["legivel_ffprobe"]);s.register(p.relative_to(s.root).as_posix(),"segmento_video",**info)
            s.capture(png());s.event("encerramento");publish(s);self.assertIn("OK",verify(export_zip(s.root)))
        finally:s.close()
