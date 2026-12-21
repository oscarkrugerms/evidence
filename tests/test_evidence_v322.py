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
