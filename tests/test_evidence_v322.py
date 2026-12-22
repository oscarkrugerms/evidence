"""Synthetic regressions for HML-WIN-001/002 and Linux packaging."""
import os, sys, shutil, subprocess, tempfile, unittest, json
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError
from core import Session, verify, export_zip
from reports import publish, description
import web_evidence as web
import rfc3161

ROOT=Path(__file__).resolve().parents[1]

class Regression322(unittest.TestCase):
    def test_package_includes_all_regression_tests(self):
        from install_evidence import FILES
        self.assertTrue({str(p.relative_to(ROOT).as_posix()) for p in (ROOT/'tests').glob('test_*.py')} <= set(FILES))
        self.assertIn('Verificar.sh',FILES)

    def test_linux_browser_cache(self):
        from linux_support import browser_env
        with patch.dict(os.environ,{'PLAYWRIGHT_BROWSERS_PATH':'shared'}):
            self.assertEqual(browser_env()['PLAYWRIGHT_BROWSERS_PATH'],str(ROOT/'browser-runtime'))
            self.assertEqual(os.environ['PLAYWRIGHT_BROWSERS_PATH'],'shared')

    @unittest.skipUnless(sys.platform=='linux' and shutil.which('sh') and shutil.which('python3'),'shell Linux necessário')
    def test_standalone_verifier_and_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            s=Session.create(td,'prints','','Teste','',None)
            try:
                s.event('encerramento');publish(s);archive=export_zip(s.root)
                for path in (s.root,archive):
                    r=subprocess.run(['sh',str(ROOT/'Verificar.sh'),str(path)],capture_output=True,text=True)
                    self.assertEqual(r.returncode,0,r.stderr);self.assertIn('OK:',r.stdout)
                (s.root/'Relatorio.pdf').write_bytes(b'adulterado')
                self.assertNotEqual(subprocess.run(['sh',str(ROOT/'Verificar.sh'),str(s.root)],capture_output=True).returncode,0)
            finally:s.close()

    @unittest.skipUnless(sys.platform=="linux" and shutil.which("sh") and shutil.which("python3"),"shell Linux necessário")
    def test_standalone_organized_dossier(self):
        import organized
        with tempfile.TemporaryDirectory() as td:
            s=Session.create(td,"prints","","Teste","",None,organized=True)
            try:
                s.event("encerramento");publish(s);organized.present(s.root)
                folder=organized.outer(s.root)
                for path in (folder,s.root):
                    r=subprocess.run(["sh",str(ROOT/"Verificar.sh"),str(path)],capture_output=True,encoding="utf-8")
                    self.assertEqual(r.returncode,0,r.stderr);self.assertIn("Cópias de apresentação conferidas",r.stdout)
                (folder/"Relatorio.pdf").write_bytes(b"adulterado")
                self.assertNotEqual(subprocess.run(["sh",str(ROOT/"Verificar.sh"),str(folder)],capture_output=True).returncode,0)
            finally:s.close()

    def test_rejected_url_redacted_and_no_network(self):
        with tempfile.TemporaryDirectory() as td:
            s=Session.create(td,'web','','Teste','',None)
            try:
                for collect in (web.collect_full_page,web.remote_collect):
                    with self.assertRaises(ValueError):collect(s,'https://example.org/?token=super-secret',fetch=lambda *_:self.fail('network'))
                    self.assertEqual(s.events[-1]['tipo'],'falha_web')
                    self.assertNotIn('super-secret',json.dumps(s.events[-1]))
            finally:s.close()

    def test_tsa_retry_only_transient(self):
        with patch('rfc3161._fetch_once',side_effect=[URLError(TimeoutError()),b'ok']) as fn,patch('rfc3161.time.sleep'):
            self.assertEqual(rfc3161.fetch('https://example.org'),b'ok')
            self.assertEqual(fn.call_count,2)
        with patch('rfc3161._fetch_once',side_effect=ValueError('pin')) as fn:
            with self.assertRaises(ValueError):rfc3161.fetch('https://example.org')
            self.assertEqual(fn.call_count,1)

    def test_editorial_video(self):
        for duration in (15.0,"15.000000"):
            value=description({'tipo':'segmento_video','dados':{'duracao_s':duration,'legivel_ffprobe':True}}, {})
            self.assertIn('15,00 s',value);self.assertNotIn('True',value)

    def test_scroll_bounded(self):
        class Page:
            pos=0
            def evaluate(self,js):
                if 'scrollWidth' in js:return {'w':1365,'h':2496}
                if 'viewport' in js:return {'y':self.pos,'viewport':900}
                if 'scrollBy' in js:self.pos=min(1596,self.pos+720)
                if 'scrollTo' in js:self.pos=0
                if 'document.images' in js:return 1
            def wait_for_timeout(self,_):pass
        p=Page();r=web.prepare_page(p)
        self.assertEqual(r['estado'],'fundo_estavel_observado');self.assertEqual(p.pos,0)
        self.assertEqual(r['completude'],'não garantida')
        self.assertLessEqual(r['passos'],40)

class QtRegression322(unittest.TestCase):
    def test_end_confirmation_hides_bar_and_restores_on_cancel(self):
        script="""
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtCore import Qt
import evidence_gui,traceback
def exercise(w):
    try:
        w.s=object();w.bar.show()
        def cancel(box):
            assert w.busy and not w.bar.isVisible(), (w.busy,w.bar.isVisible(),box.windowTitle())
            assert box.windowFlags() & Qt.WindowType.WindowStaysOnTopHint, (box.windowTitle(),box.windowFlags())
            return QMessageBox.StandardButton.No
        QMessageBox.exec=cancel
        w.end();assert w.bar.isVisible() and not w.busy
        w.bar.hide();w.end();assert not w.bar.isVisible() and not w.busy
        w.s=None; QApplication.instance().exit(0)
    except BaseException:
        traceback.print_exc(); QApplication.instance().exit(1)
raise SystemExit(evidence_gui.gui(True,exercise))
"""
        with tempfile.TemporaryDirectory() as td:
            r=subprocess.run([sys.executable,'-'],input=script,text=True,encoding='utf-8',capture_output=True,cwd=ROOT,env={**os.environ,'QT_QPA_PLATFORM':'offscreen','XDG_DATA_HOME':td,'LOCALAPPDATA':td},timeout=45)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)

class Regression323(unittest.TestCase):
    def test_responses(self):
        from core import now
        from audit import web_rows
        with tempfile.TemporaryDirectory() as td:
            s=Session.create(td,'web','','Teste','',None)
            try:
                for status in (200,403,404,429,500,502,503,504,None):
                    def response(url):
                        return b'\x89PNG\r\n\x1a\n',dict(metodo="teste",captura=now(),dimensoes_px=[10,10],
                            status=status,url_final="https://example.org/final")
                    e=web.collect_full_page(s,'https://example.org',response)
                    self.assertEqual(bool(e['dados']['aviso_http']),status!=200)
                    self.assertEqual(s.events[-1]['tipo'],'web_http' if status==200 else 'web_aviso')
                    self.assertTrue((s.root/e['dados']['arquivo']).exists())
                self.assertIn("HTTP 403",str(web_rows(s.events)))
                self.assertIn("/final",str(web_rows(s.events)))
            finally:s.close()

    def test_local_report_warning(self):
        from PIL import Image
        from core import now
        import io
        with tempfile.TemporaryDirectory() as td:
            s=Session.create(td,"web","","Teste","",None)
            try:
                buf=io.BytesIO()
                Image.new("RGB",(100,80)).save(buf,format="PNG")
                web.collect_full_page(s,"https://example.org",lambda url:(buf.getvalue(),
                    dict(metodo="teste",captura=now(),dimensoes_px=[100,80],status=403,url_final=url)))
                s.event("encerramento")
                publish(s)
                html=(s.root/"Relatorio.html").read_text(encoding="utf8")
                self.assertIn("1 registro(s) web",html)
                self.assertIn("HTTP 403",html)
                self.assertNotIn("Página web integral",html)
            finally:s.close()

    def test_errors(self):
        from reports import clock_text
        from verifier_gui import failure_message
        from finalizacao import ocsp_explanation
        for reason,expected in [('getaddrinfo failed','DNS'),('ERR_CERT_INVALID','TLS'),('Timeout','Tempo'),('ERR_CONNECTION_REFUSED','conexão')]:
            self.assertIn(expected,web.web_error(Exception(reason)))
        self.assertIn("ZIP",failure_message("Bad offset for central directory"))
        self.assertIn("inconclusiva",ocsp_explanation(dict(estado="indisponivel",detalhe="fora da janela")))
        self.assertIn("contador",clock_text(dict(seq=1,estado="epoca_alterada")))

    def test_inventory(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            (d/"SHA256SUMS.txt").write_text("0"*64+"  perdido.png\n")
            (d/"novo.png").touch()
            with self.assertRaisesRegex(ValueError,"perdido.png.*novo.png"):verify(d)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg')
    def test_recover_prefix(self):
        from core import hashfile
        with tempfile.TemporaryDirectory() as td:
            s=Session.create(td,'video','','Teste','',None)
            s.close()
            a=s.root/'Video/Segmento-000000.mkv'
            b=a.with_name('Segmento-000001.mkv')
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=s=64x64:r=12:d=1','-c:v','libx264',str(a)],check=True)
            b.write_bytes(b'broken')
            before=[hashfile(p) for p in (a,b)]
            s=Session.recover(s.root)
            try:
                self.assertEqual(s.events[-2]['tipo'],'video_parcial')
                self.assertEqual(len(s.events[-2]['dados']['fontes']),1)
                self.assertEqual(before,[hashfile(p) for p in (a,b)])
                publish(s)
                verify(s.root)
            finally:s.close()
            with self.assertRaisesRegex(ValueError,"já publicada"):Session.recover(s.root)

    def test_installer_changed_after_download(self):
        from test_evidence_v250 import MANIFEST,EXE,DIGEST
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        import update_auth,updates
        key=Ed25519PrivateKey.generate()
        with tempfile.TemporaryDirectory() as td,patch("update_auth.trusted_key",return_value=key.public_key()):
            d=Path(td)
            for name in ('SHA256SUMS.txt','SHA256SUMS-linux.txt'):
                (d/name).write_bytes(MANIFEST)
                (d/(name+'.sig')).write_bytes(key.sign(update_auth.payload(MANIFEST)))
            (d/EXE).write_bytes(b'modificado')
            with self.assertRaisesRegex(ValueError,"SHA-256 divergente"):updates.handoff(d/EXE,DIGEST)


class Regression324(unittest.TestCase):
    def test_navigation_failure(self):
        for code in (403,404,429,500,503):
            msg=web.web_error(Exception(f"HTTP {code}. Navegação interrompida, sem imagem. Page.goto: Call log:"))
            self.assertIn(str(code),msg)
            self.assertNotIn("Page.goto",msg)
            self.assertIn("sem imagem",msg)

    def test_incomplete_images(self):
        from core import now
        with tempfile.TemporaryDirectory() as td:
            s=Session.create(td,"web","","Teste","",None)
            try:
                e=web.collect_full_page(s,"https://example.org",lambda url:(b"\x89PNG\r\n\x1a\n",
                    dict(metodo="teste",captura=now(),dimensoes_px=[10,10],status=200,url_final=url+"/fim",
                         rolagem={"imagens_pendentes_ou_com_falha":2})))
                self.assertIn("falha: 2",e["dados"]["aviso_http"])
                self.assertTrue(e["dados"]["url_final"].endswith("/fim"))
                self.assertEqual(s.events[-1]["tipo"],"web_aviso")
            finally:s.close()

    def test_ocsp_window(self):
        from datetime import datetime,timedelta,timezone
        t=datetime.now(timezone.utc)
        d=timedelta(days=1)
        rfc3161.check_ocsp_times(t-d,t+d,t,t)
        for a,b,c in [(t,None,t),(t+d,t+d,t),(t-d,t-d,t),(t,t+d,t+d),(t-8*d,t+d,t)]:
            with self.assertRaisesRegex(ValueError,"fora da janela"):rfc3161.check_ocsp_times(a,b,c,t)

    def test_facsimile(self):
        from finalizacao import remote_pages,precision_text
        import io
        from reportlab.pdfgen.canvas import Canvas
        data=io.BytesIO()
        c=Canvas(data)
        for i in range(3):
            c.drawString(42,42,str(i))
            c.showPage()
        c.save()
        pages=list(remote_pages(data.getvalue(),2))
        self.assertEqual([(i,n) for i,n,_ in pages],[(1,3),(2,3)])
        self.assertEqual(precision_text("unspecified seconds, 0x01F4 millis, unspecified micros"),"500 ms")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg")
    def test_partial_and_frames(self):
        import recording
        with tempfile.TemporaryDirectory() as td:
            s=Session.create(td,"video","","Teste","",None)
            try:
                a=s.root/"Video/Segmento-000000.mkv"
                subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=64x64:r=12:d=1","-c:v","libx264",str(a)],check=True)
                b=a.with_name("Segmento-000001.mkv")
                b.write_bytes(b"broken")
                for path in (a,b):s.register("Video/"+path.name,"segmento_video")
                s.event("falha_gravacao",motivo="Teste")
                s.compare_frames=True
                self.assertEqual(recording.finalize_video(s)["estado"],"parcial")
                self.assertEqual(s.events[-1]["dados"]["quadros_conferidos"],12)
                self.assertEqual(s.events[-1]["dados"]["excluidos"],["Video/"+b.name])
                with self.assertRaisesRegex(ValueError,"Divergência"):
                    recording.compare_video("ffmpeg",[a,a],s.root/"Video/Gravacao-consolidada.mp4")
            finally:s.close()
