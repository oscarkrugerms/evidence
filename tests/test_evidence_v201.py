import io, json, re, shutil, subprocess, tempfile, unittest
from pathlib import Path
from PIL import Image
from core import Session, verify, export_zip, hashfile
from presentation import model, br, duration
from reports import publish
from recording import consolidate_mp4, probe_video, finalize_video, requires_mp4
def png(size):
    out=io.BytesIO();Image.new("RGB",size,"#e6eff5").save(out,"PNG");return out.getvalue()
class Changes(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.parent=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def session(self,mode="prints"):return Session.create(self.parent,mode,"Teste","Oscar","Teste 2.0.1",[0,0,2560,1440])
    def test_observation_links_and_context(self):
        s=self.session()
        try:
            a=s.capture(png((1200,700)))
            s.event("observacao",texto="Última",vinculo="ultima",captura_seq=a["seq"])
            s.event("observacao",texto="Segunda",vinculo="proxima",captura_seq=None)
            c=s.capture(png((1200,700)),papel="contexto")
            b=s.capture(png((400,600)),contexto_seq=c["seq"],regiao_px=[0,0,400,600])
            s.event("observacao",texto="Pendente",vinculo="proxima")
            s.event("observacao",texto="Geral",vinculo="sessao")
            all_,sel,notes=model(s.events)
            self.assertEqual(len(all_),2);self.assertEqual(all_[1]["context"],c)
            self.assertEqual(all_[0]["notes"][0]["text"],"Última")
            self.assertEqual(all_[1]["notes"][0]["text"],"Segunda")
            self.assertIn("não realizada",notes[0]["text"]);self.assertEqual(notes[1]["text"],"Geral")
        finally:s.close()
    def test_selected_images_preserved_and_pdf_orientation(self):
        s=self.session()
        try:
            a=s.capture(png((1600,900)),captura={"local":"2026-12-18T15:00:00-04:00"})
            c=s.capture(png((1600,900)),papel="contexto")
            b=s.capture(png((500,900)),contexto_seq=c["seq"],regiao_px=[0,0,500,900])
            omitted=s.capture(png((900,900)))
            s.event("observacao",texto="Observação em destaque",vinculo="ultima",captura_seq=omitted["seq"])
            s.event("fim_coleta");s.event("selecao_relatorio",capturas_seq=[a["seq"],b["seq"]]);s.event("encerramento")
            publish(s);h=(s.root/"Relatorio.html").read_text(encoding="utf-8")
            self.assertIn("2 de 3 capturas",h);self.assertIn("18/12/2026 às 15h00min00s",h)
            self.assertNotIn('src="'+omitted["dados"]["arquivo"]+'"',h)
            self.assertIn(omitted["dados"]["arquivo"],h);self.assertIn("Observação em destaque",h)
            self.assertIn('src="'+c["dados"]["arquivo"]+'"',h)
            self.assertEqual(hashfile(s.root/omitted["dados"]["arquivo"]),omitted["dados"]["sha256"])
            pdf=(s.root/"Relatorio.pdf").read_bytes()
            boxes=re.findall(rb'/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]',pdf)
            self.assertTrue(any(float(w)>float(h) for w,h in boxes));self.assertTrue(any(float(h)>float(w) for w,h in boxes))
            self.assertIn("OK",verify(export_zip(s.root)))
        finally:s.close()
    def test_empty_selection(self):
        s=self.session()
        try:
            s.capture(png((500,500)));s.event("selecao_relatorio",capturas_seq=[]);s.event("encerramento")
            publish(s);self.assertIn("0 de 1 capturas", (s.root/"Relatorio.html").read_text(encoding="utf-8"));self.assertIn("OK",verify(s.root))
        finally:s.close()
    def test_time(self):
        self.assertIn("UTC-04:00",br("2026-12-18T15:00:00-04:00"));self.assertEqual(duration(62_000_000_000),"1 min 02 s")
    def test_invalid_selection(self):
        s=self.session()
        try:s.event("selecao_relatorio",capturas_seq=[99]);self.assertRaises(ValueError,model,s.events)
        finally:s.close()
    def test_long_observation(self):
        s=self.session()
        try:
            a=s.capture(png((1600,900)));s.event("observacao",texto=("Observação longa. "*1000),vinculo="ultima",captura_seq=a["seq"])
            s.event("encerramento");publish(s);self.assertIn("OK",verify(s.root))
        finally:s.close()
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg indisponível")
    def test_real_mp4_remux_and_originals(self):
        s=self.session("hibrido")
        try:
            subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-f","lavfi","-i","color=c=blue:s=320x240:r=10","-t","3","-c:v","libx264","-g","10","-f","segment","-segment_time","1","-reset_timestamps","1",str(s.root/"Video/Segmento-%06d.mkv")],check=True,timeout=30)
            orig={}
            for p in sorted((s.root/"Video").glob("*.mkv")):
                orig[p]=hashfile(p);s.register(p.relative_to(s.root).as_posix(),"segmento_video",**probe_video("ffprobe",p))
            result=finalize_video(s);self.assertEqual(result["estado"],"gerado");e=s.events[-1];self.assertEqual(e["tipo"],"video_derivado");self.assertGreaterEqual(len(e["dados"]["fontes"]),2)
            self.assertTrue(probe_video("ffprobe",s.root/e["dados"]["arquivo"])["legivel_ffprobe"])
            for p,h in orig.items():self.assertEqual(hashfile(p),h)
            with self.assertRaises(FileExistsError):consolidate_mp4(s)
            s.event("encerramento");publish(s);self.assertIn("OK",verify(export_zip(s.root)))
        finally:s.close()
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg indisponível")
    def test_mp4_refuses_interrupted(self):
        s=self.session("video")
        try:
            p=s.root/"Video/Segmento-000000.mkv";p.write_bytes(b"bad")
            s.register("Video/Segmento-000000.mkv","segmento_video",legivel_ffprobe=False);s.event("falha_gravacao",motivo="Teste")
            with self.assertRaises(ValueError):consolidate_mp4(s)
            self.assertFalse((s.root/"Video/Gravacao-consolidada.mp4").exists());self.assertEqual(p.read_bytes(),b"bad")
        finally:s.close()

    def test_mandatory_video_modes(self):
        from unittest.mock import patch
        for mode in ("video","hibrido","prints"):
            s=self.session(mode)
            try:
                with patch("recording.consolidate_mp4",side_effect=ValueError("erro sintético")) as fn:
                    result=finalize_video(s)
                    if mode=="prints":
                        self.assertFalse(requires_mp4(mode));fn.assert_not_called()
                        self.assertEqual(result["estado"],"nao_aplicavel")
                    else:
                        self.assertTrue(requires_mp4(mode));fn.assert_called_once_with(s)
                        self.assertEqual(result["estado"],"falha")
                        self.assertEqual(s.events[-1]["tipo"],"falha_mp4")
                        self.assertFalse((s.root/"Video/Gravacao-consolidada.mp4").exists())
            finally:s.close()
