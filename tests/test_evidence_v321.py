"""Regressions for defects identified in the 3.2.0 homologation."""
import os, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class UIRegression321(unittest.TestCase):
    def run_qt(self,script):
        with tempfile.TemporaryDirectory() as tmp:
            env={**os.environ,"QT_QPA_PLATFORM":"offscreen","XDG_DATA_HOME":tmp,"LOCALAPPDATA":tmp,"EVIDENCE_LANG":"en","EVIDENCE_UI_TEST_ROOT":tmp}
            # Pass UTF-8 source via stdin, not argv (which may use an ASCII locale).
            proc=subprocess.run([sys.executable,"-"],input=script,cwd=ROOT,env=env,timeout=45,capture_output=True,encoding="utf-8",errors="replace")
            self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
    def test_empty_relative_missing_destination_rejected(self):
        self.run_qt("""
from PySide6.QtWidgets import QApplication,QMessageBox
from pathlib import Path
import evidence_gui,os,traceback
def exercise(w):
    try:
        errors=[];w.error=errors.append
        QMessageBox.question=lambda *a,**kw: (_ for _ in ()).throw(AssertionError('unexpected confirmation'))
        for raw in ('','  ','relative',str(Path(os.environ['EVIDENCE_UI_TEST_ROOT'])/'missing')):
            w.dest.setText(raw); w.start()
            assert w.s is None and 'pasta de destino existente' in str(errors[-1])
        assert len(errors)==4 and not list(Path(os.environ['EVIDENCE_UI_TEST_ROOT']).rglob('EV-*'))
        w.mode.setCurrentIndex(3);w.operator.setText('Teste');w.dest.setText(os.environ['EVIDENCE_UI_TEST_ROOT'])
        calls=[];QMessageBox.question=lambda *a,**kw:(calls.append(1) or QMessageBox.StandardButton.No)
        w.start();assert calls==[1] and w.s is None
        QApplication.instance().exit(0)
    except BaseException:
        traceback.print_exc();QApplication.instance().exit(1)
raise SystemExit(evidence_gui.gui(True,exercise))
""")
    def test_compact_pages_and_portuguese(self):
        self.run_qt("""
from PySide6.QtWidgets import QApplication,QScrollArea,QPushButton,QLineEdit
from PySide6.QtCore import QLocale
import evidence_gui,traceback
def exercise(w):
    try:
        w.resize(580,480);w.navigate(1);QApplication.processEvents()
        panel=w.sessionlayout.itemAt(0).widget()
        sc=panel.findChild(QScrollArea)
        assert sc.verticalScrollBar().maximum()>0
        b=next(b for b in panel.findChildren(QPushButton) if b.text()=='Complementar Bitcoin')
        sc.ensureWidgetVisible(b);assert sc.viewport().rect().contains(b.mapTo(sc.viewport(),b.rect().center()))
        w.navigate(2);QApplication.processEvents()
        sc=w.verifier.findChild(QScrollArea)
        for f in w.verifier.findChildren(QLineEdit):
            sc.ensureWidgetVisible(f);assert f.height()>=32 and sc.viewport().rect().contains(f.mapTo(sc.viewport(),f.rect().center()))
        assert w.nav.button(0).text()=='Início'
        assert QLocale().name()=='pt_BR'
        assert not any('English' in b.text() for b in w.findChildren(QPushButton))
        w.navigate(1);QApplication.processEvents()
        assert w.sessionlayout.count()==1
        QApplication.instance().exit(0)
    except BaseException:
        traceback.print_exc();QApplication.instance().exit(1)
raise SystemExit(evidence_gui.gui(True,exercise))
""")
    def test_result_local_zip_and_mp4_open_canonical(self):
        self.run_qt("""
from PySide6.QtWidgets import QApplication,QDialog,QPushButton
from pathlib import Path
from core import Session,verify
import evidence_gui,os,traceback,organized,ui_theme
opened=[];ui_theme.open_local=opened.append
def exercise(w):
    try:
        w.profile.setCurrentIndex(1)
        s=Session.create(Path(os.environ['EVIDENCE_UI_TEST_ROOT']),'video','UI','Teste','',[0,0,100,100],organized=True);w.s=s
        w.review=lambda s:[]
        v=s.root/'Video/Gravacao-consolidada.mp4';v.write_bytes(b'video teste')
        s.register('Video/Gravacao-consolidada.mp4','video_derivado',duracao_s=1)
        def result(d):
            buttons={b.text():b for b in d.findChildren(QPushButton)}
            buttons['Abrir ZIP da coleta (local)'].click()
            buttons['Abrir MP4 (auditoria)'].click()
            return 0
        w.error=lambda e: (_ for _ in ()).throw(e)
        QDialog.exec=result
        w.end(False)
        assert opened[1]==v and opened[0].is_file()
        assert 'OK' in verify(opened[0])
        assert not list(organized.outer(s.root).glob('*.mp4'))
        QApplication.instance().exit(0)
    except BaseException:
        traceback.print_exc();QApplication.instance().exit(1)
import recording
recording.finalize_video=lambda s:{'estado':'gerado','arquivo':'Video/Gravacao-consolidada.mp4'}
raise SystemExit(evidence_gui.gui(True,exercise))
""")

class ReportRegression321(unittest.TestCase):
    def test_video_heading_kept_with_body_and_no_forced_reference_page(self):
        import editorial
        from core import Session,digest
        from reports import publish
        from pypdf import PdfReader
        with tempfile.TemporaryDirectory() as td:
            s=Session.create(td,"video","Teste","Teste","",[0,0,100,100],organized=True)
            try:
                name="Video/Gravacao-consolidada.mp4";(s.root/name).write_bytes(b"synthetic")
                s.register(name,"video_derivado",duracao_s=1);s.event("encerramento");publish(s)
                result=editorial.summary(s.events,{},{"subject":"CN=Teste"},[],[],"imediato")
                result["package"]={"arquivo":"Evidencias.zip","sha256":digest(b"zip"),"bytes":3}
                result["video"]={"arquivo":name+" (no ZIP)","sha256":digest(b"synthetic"),"bytes":9,"duracao_s":1}
                pdf=Path(td)/"report.pdf";publish(s,pdf_only=pdf,final_fields=[("Teste","OK")],emission_mode="imediato",executive=result)
                pages=[" ".join(p.extract_text().split()) for p in PdfReader(pdf).pages]
                idx=next(i for i,p in enumerate(pages) if "Gravação de tela" in p)
                self.assertIn("A derivação do vídeo",pages[idx])
                idx2=next(i for i,p in enumerate(pages) if "Referências temporais e validação" in p)
                self.assertLessEqual(idx2,idx+1)
                self.assertTrue(any("Cronologia de eventos" in p for p in pages))
            finally:s.close()
