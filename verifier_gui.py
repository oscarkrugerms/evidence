"""Stand-alone report verifier; does not acquire or modify evidence."""
import json, sys
from pathlib import Path

def dialog(parent=None):
    from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QLineEdit,QFileDialog,QPlainTextEdit,QCheckBox,QMessageBox)
    from PySide6.QtCore import QTimer
    import threading
    from audit import verify_all,export_verification,export_verification_pdf,verification_summary
    d=QDialog(parent);d.setWindowTitle("Evidence — Verificador independente");d.resize(850,630)
    l=QVBoxLayout(d);heading=QLabel("Conferir PDF, ZIP e MP4");heading.setStyleSheet("font-size:22px;font-weight:bold;color:#18354c");l.addWidget(heading)
    l.addWidget(QLabel("O PDF deve ser o relatório digital assinado. ZIP e MP4 são opcionais."))
    files={}
    for label,ext in (("Relatório PDF","pdf"),("Pacote de evidências","zip"),("Vídeo consolidado","mp4")):
        row=QHBoxLayout();row.addWidget(QLabel(label));field=QLineEdit();files[ext]=field;row.addWidget(field)
        b=QPushButton("Selecionar…");b.clicked.connect(lambda checked=False,f=field,e=ext:f.setText(QFileDialog.getOpenFileName(d,"Selecionar arquivo",f.text(),e.upper()+" (*."+e+")")[0] or f.text()));row.addWidget(b);l.addLayout(row)
    online=QCheckBox("Consultar também Bitcoin pela internet (opcional)");l.addWidget(online)
    details=QPlainTextEdit();details.setReadOnly(True);l.addWidget(details,1)
    row=QHBoxLayout();run=QPushButton("Verificar");save=QPushButton("Exportar HTML");save.setEnabled(False);row.addWidget(run);row.addWidget(save);pdfsave=QPushButton("Exportar PDF");pdfsave.setEnabled(False);row.addWidget(pdfsave);l.addLayout(row)
    state={};timer=QTimer(d);timer.setInterval(100)
    def check():
        if state.get("worker") and state["worker"].is_alive():return
        args=[x.text().strip() or None for x in files.values()]
        if not args[0]:QMessageBox.warning(d,"Evidence","Selecione o PDF assinado.");return
        net=online.isChecked();details.setPlainText("Conferindo…");run.setEnabled(False);save.setEnabled(False);pdfsave.setEnabled(False);state.clear()
        def work():
            try:state["result"]=verify_all(*args,online=net)
            except Exception as e:state["error"]=str(e)
        state["worker"]=threading.Thread(target=work,daemon=True);state["worker"].start();timer.start()
    def poll():
        if state["worker"].is_alive():return
        timer.stop();run.setEnabled(True)
        if "result" in state:details.setPlainText(verification_summary(state["result"])+"\n\n"+json.dumps(state["result"],ensure_ascii=False,indent=2));save.setEnabled(True);pdfsave.setEnabled(True)
        else:details.setPlainText("FALHA: "+state["error"])
    def export(as_pdf=False):
        p=QFileDialog.getExistingDirectory(d,"Pasta para relatório de verificação",str(Path(files["pdf"].text()).parent))
        if p:
            try:QMessageBox.information(d,"Evidence",str((export_verification_pdf if as_pdf else export_verification)(state["result"],p)))
            except Exception as e:QMessageBox.critical(d,"Evidence",str(e))
    run.clicked.connect(check);save.clicked.connect(lambda:export());pdfsave.clicked.connect(lambda:export(True));timer.timeout.connect(poll)
    from language import apply
    apply(d)
    return d

def main(smoke=False):
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QTimer
    from core import Lock
    lock=None
    try:
        from linux_support import state_dir
        if not smoke:lock=Lock(state_dir()/".app.lock")
        app=QApplication(sys.argv[:1]);d=dialog();d.show()
        if smoke:QTimer.singleShot(100,app.quit)
        return app.exec()
    finally:
        if lock:lock.close()

if __name__=="__main__":raise SystemExit(main("--smoke" in sys.argv))
