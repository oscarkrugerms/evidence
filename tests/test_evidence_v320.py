"""Qt-based user workflow regression, using an isolated profile and fake inputs."""
import os, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
class UIRegression(unittest.TestCase):
    def run_qt(self,script):
        with tempfile.TemporaryDirectory() as tmp:
            env={**os.environ,"QT_QPA_PLATFORM":"offscreen","XDG_DATA_HOME":tmp,"LOCALAPPDATA":tmp,"EVIDENCE_LANG":"pt","EVIDENCE_UI_TEST_ROOT":tmp}
            # Pass UTF-8 source via stdin, not argv (which may use an ASCII locale).
            proc=subprocess.run([sys.executable,"-"],input=script,cwd=ROOT,env=env,timeout=45,capture_output=True,encoding="utf-8",errors="replace")
            self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
    def test_home_profiles_navigation_and_controls(self):
        self.run_qt("""
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from pathlib import Path
from core import Session
import evidence_gui,os,traceback
def exercise(w):
    try:
        assert w.mode.currentData()=='prints'
        QTest.mouseClick(w.modecards.button(3),Qt.MouseButton.LeftButton)
        assert w.mode.currentData()=='web' and not w.bar.print.isEnabled()
        w.profile.setCurrentIndex(1)
        assert not any(x.isChecked() for x in (w.sign,w.tsa,w.ntp,w.ots))
        w.profile.setCurrentIndex(0)
        assert w.sign.isChecked() and w.tsa.isChecked() and not w.ots.isChecked()
        for i in (1,2,3,0):
            QTest.mouseClick(w.nav.button(i),Qt.MouseButton.LeftButton)
            assert w.pages.currentIndex()==i
        w.themeselect.setCurrentIndex(2); assert '#172331' in QApplication.instance().styleSheet()
        w.s=Session.create(Path(os.environ['EVIDENCE_UI_TEST_ROOT']),'web','UI','Teste','',None,organized=True)
        w.set_active(True);w.bar.show();w.hide();w.hide_controls()
        assert w.isVisible() or (w.tray and w.tray.isVisible())
        w.restore_controls();assert w.bar.isVisible()
        QMessageBox.question=lambda *a,**kw:QMessageBox.StandardButton.No
        w.end();assert w.s is not None
        w.s.close();w.s=None;w.bar.hide();QApplication.instance().exit(0)
    except BaseException:
        traceback.print_exc();QApplication.instance().exit(1)
raise SystemExit(evidence_gui.gui(True,exercise))
""")
    def test_region_cancel_and_confirm(self):
        self.run_qt("""
from PySide6.QtWidgets import QApplication,QDialog
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt,QPoint
from pathlib import Path
from core import Session
from PIL import Image,ImageGrab
import evidence_gui,os,traceback
def exercise(w):
    try:
        w.s=Session.create(Path(os.environ['EVIDENCE_UI_TEST_ROOT']),'prints','UI','Teste','',None,organized=True)
        w.tray=None;w.context.setChecked(False)
        w.error=lambda e: (_ for _ in ()).throw(e)
        ImageGrab.grab=lambda **kw:Image.new('RGB',(800,600),'white')
        import linux_support;linux_support.display_name=lambda: ':0'
        original=QDialog.exec
        QDialog.exec=lambda self:0
        w.perform_capture(True,False)
        assert w.s.events[-1]['tipo']=='captura_cancelada'
        def select(d):
            d.show();QApplication.processEvents()
            t=d.target();a=QPoint(t.x()+t.width()//4,t.y()+t.height()//4);b=QPoint(t.x()+t.width()//2,t.y()+t.height()//2)
            QTest.mousePress(d,Qt.MouseButton.LeftButton,pos=a);QTest.mouseMove(d,b);QTest.mouseRelease(d,Qt.MouseButton.LeftButton,pos=b)
            assert d.confirm.isEnabled() and d.result()==0
            QTest.mouseClick(d.confirm,Qt.MouseButton.LeftButton)
            return d.result()
        QDialog.exec=select
        w.perform_capture(True,False)
        QDialog.exec=original
        assert w.s.events[-1]['tipo']=='captura'
        assert w.s.events[-1]['dados']['regiao_px']
        w.s.close();w.s=None;QApplication.instance().exit(0)
    except BaseException:
        traceback.print_exc();QApplication.instance().exit(1)
raise SystemExit(evidence_gui.gui(True,exercise))
""")
    def test_finish_confirmation_blocks_reentry_and_releases_on_cancel(self):
        self.run_qt("""
from PySide6.QtWidgets import QApplication,QMessageBox,QDialog
from PySide6.QtTest import QTest
from PySide6.QtCore import QTimer
from pathlib import Path
from core import Session,verify
import evidence_gui,os,traceback
def exercise(w):
    try:
        w.profile.setCurrentIndex(1)
        s=Session.create(Path(os.environ['EVIDENCE_UI_TEST_ROOT']),'prints','UI','Teste','',None,organized=True)
        w.s=s
        w.set_active(True)
        calls=[]
        def question(*a,**kw):
            calls.append(1)
            if len(calls)==1:
                # Simulate another native hotkey during the modal event loop.
                w.hot.dispatch(4)
                QTest.qWait(30)
                assert len(calls)==1
                assert w.s is s and w.busy
            return QMessageBox.StandardButton.No
        QMessageBox.question=question
        w.end()
        assert not w.busy and w.s is s and len(calls)==1
        def bad_question(*a,**kw):raise RuntimeError('dialog error')
        QMessageBox.question=bad_question
        try:w.end()
        except RuntimeError:pass
        else:raise AssertionError('expected dialog error')
        assert not w.busy and w.s is s
        QMessageBox.question=lambda *a,**kw:QMessageBox.StandardButton.Yes
        QDialog.exec=lambda self:0
        w.error=lambda e: (_ for _ in ()).throw(e)
        w.end()
        assert w.s is None and not w.busy
        assert [e['tipo'] for e in s.events].count('encerramento')==1
        assert 'OK' in verify(s.root)
        QApplication.instance().exit(0)
    except BaseException:
        traceback.print_exc();QApplication.instance().exit(1)
raise SystemExit(evidence_gui.gui(True,exercise))
""")
    def test_local_and_transport_zip_pdf_summaries(self):
        from core import Session,manifest,export_zip,verify
        from pypdf import PdfReader
        import audit
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/"root";root.mkdir()
            (root/"original.txt").write_bytes(b"original")
            manifest(root)
            archive=export_zip(root,Path(td)/"Evidencias.zip")
            local={"verificacao_local":verify(archive)}
            summary=audit.verification_summary(local)
            self.assertIn("integridade relativa ao manifesto",summary)
            self.assertIn("não conferida nesta modalidade",summary)
            self.assertNotIn("Manifesto e cadeia: não conferidos",summary)
            # A legacy transport archive returns verify_all's structured results.
            transport={"verificacao_local":{"assinatura":{"assinatura_criptografica":True},
                "manifesto_e_cadeia_incorporados":True,"arquivos_originais":"OK: mídia conferida",
                "mp4":"SHA-256 conferido","rfc3161_coleta":{"estado":"verificado_rfc3161"},
                "dossie_transporte":"Componentes conferidos; o ZIP externo não é objeto da própria assinatura."}}
            for result,expected in ((local,"integridade relativa ao manifesto"),(transport,"Assinatura criptográfica: conferida")):
                with self.subTest(result=result):
                    pdf=audit.export_verification_pdf(result,td)
                    first=PdfReader(pdf).pages[0].extract_text()
                    self.assertIn(expected,first)
                    self.assertNotIn("Manifesto e cadeia: não conferidos",first)
                    if result is transport:
                        self.assertIn("Originais: OK: mídia conferida",first)
                        self.assertIn("ZIP externo não é objeto da própria assinatura",first)
                    else:self.assertIn("Assinatura criptográfica: não conferida nesta modalidade",first)
    def test_verifier_invalidates_after_change(self):
        self.run_qt("""
from PySide6.QtWidgets import QApplication,QLineEdit,QPushButton,QCheckBox
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from pathlib import Path
import os,audit
from verifier_gui import dialog
app=QApplication([])
d=dialog();d.show()
p=Path(os.environ['EVIDENCE_UI_TEST_ROOT'])/'a.pdf';p.write_bytes(b'fake')
audit_result={'assinatura':{'assinatura_criptografica':True},'manifesto_e_cadeia_incorporados':True}
# The dialog imports audit functions at construction: rebuild with deterministic test result.
audit.verify_all=lambda *a,**kw:dict(audit_result)
d.close();d=dialog();d.show()
fields=d.findChildren(QLineEdit)
buttons={b.text():b for b in d.findChildren(QPushButton)}
fields[0].setText(str(p))
QTest.mouseClick(buttons['Verificar'],Qt.MouseButton.LeftButton)
for _ in range(40):
    QTest.qWait(50)
    if buttons['Exportar PDF'].isEnabled():break
assert buttons['Exportar PDF'].isEnabled()
fields[0].setText(str(p.with_name('different.pdf')))
assert not buttons['Exportar PDF'].isEnabled() and not buttons['Exportar HTML'].isEnabled()
fields[0].setText(str(p));QTest.mouseClick(buttons['Verificar'],Qt.MouseButton.LeftButton)
for _ in range(40):
    QTest.qWait(50)
    if buttons['Exportar PDF'].isEnabled():break
assert buttons['Exportar PDF'].isEnabled()
d.findChild(QCheckBox).setChecked(True)
assert not buttons['Exportar PDF'].isEnabled()
""")
if __name__=="__main__":unittest.main()
