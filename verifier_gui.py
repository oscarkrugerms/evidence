"""Independent verifier UI — read-only inputs, explicitly scoped results."""
import json, sys
from pathlib import Path

def failure_message(error):
    lower=error.lower()
    if any(t in lower for t in ("bad offset","central directory","not a zip","bad crc","bad magic","truncated file")):
        return "Não foi possível ler a estrutura do ZIP. Confira se a cópia está completa."
    if any(t in lower for t in ("openssl","cms verification","verify error","verification failure")):
        return "Falha na conferência criptográfica. Consulte os detalhes técnicos."
    return error[:260] or "Erro durante a verificação."


def dialog(parent=None, embedded=False):
    from PySide6.QtWidgets import (QWidget,QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QLineEdit,QFileDialog,QPlainTextEdit,QCheckBox,QMessageBox,QFormLayout,QScrollArea,QLayout,QGridLayout)
    from PySide6.QtCore import QTimer,QUrl,Qt
    from PySide6.QtGui import QDesktopServices
    import threading
    from audit import verify_all,export_verification,export_verification_pdf,verification_summary
    from language import tr,apply
    from core import verify
    import organized,dossier
    class Panel(QWidget if embedded else QDialog):
        def dragEnterEvent(self,e):
            if e.mimeData().hasUrls() and all(u.isLocalFile() for u in e.mimeData().urls()):e.acceptProposedAction()
        def dropEvent(self,e):
            for u in e.mimeData().urls():
                p=Path(u.toLocalFile())
                if p.is_dir():files["folder"].setText(str(p))
                elif p.suffix.lower()[1:] in files:files[p.suffix.lower()[1:]].setText(str(p))
            e.acceptProposedAction()
    d=Panel(parent);d.setWindowTitle("Evidence — Verificador independente");d.resize(850,630);d.setAcceptDrops(True)
    outer=QVBoxLayout(d);scroll=QScrollArea();scroll.setWidgetResizable(True);outer.addWidget(scroll)
    content=QWidget();scroll.setWidget(content);l=QVBoxLayout(content);l.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
    heading=QLabel(tr("Conferir evidências"));heading.setObjectName("section");l.addWidget(heading)
    hint=QLabel(tr("Arraste arquivos ou selecione o PDF assinado, ZIP, MP4 ou uma pasta. Nenhum documento é enviado automaticamente."));hint.setWordWrap(True);l.addWidget(hint)
    files={};pickers=[];form=QFormLayout()
    for label,ext in (("Relatório PDF","pdf"),("Pacote de evidências","zip"),("Vídeo consolidado","mp4"),("Pasta do dossiê","folder")):
        row=QHBoxLayout();field=QLineEdit();field.setMinimumHeight(32);field.setAccessibleName(tr(label));files[ext]=field;row.addWidget(field)
        b=QPushButton(tr("Selecionar…"))
        def pick(checked=False,f=field,e=ext):
            value=QFileDialog.getExistingDirectory(d,tr("Selecionar pasta"),f.text()) if e=="folder" else QFileDialog.getOpenFileName(d,tr("Selecionar arquivo"),f.text(),e.upper()+" (*."+e+")")[0]
            if value:f.setText(value)
        b.clicked.connect(pick);row.addWidget(b);pickers.append(b);form.addRow(tr(label),row)
    l.addLayout(form)
    online=QCheckBox(tr("Consultar também Bitcoin pela internet (opcional)"));l.addWidget(online)
    status=QLabel(tr("Aguardando arquivos."));status.setTextFormat(Qt.TextFormat.PlainText);status.setWordWrap(True);status.setObjectName("warning");l.addWidget(status)
    summary=QLabel();summary.setWordWrap(True);summary.setTextInteractionFlags(__import__("PySide6.QtCore",fromlist=["Qt"]).Qt.TextInteractionFlag.TextSelectableByMouse);l.addWidget(summary)
    details=QPlainTextEdit();details.setReadOnly(True);details.setMinimumHeight(100);details.setAccessibleName(tr("Detalhes técnicos"));details.hide();l.addWidget(details,1)
    toggle=QPushButton(tr("Detalhes técnicos"));toggle.setCheckable(True);toggle.toggled.connect(details.setVisible);l.addWidget(toggle);l.addStretch()
    row=QHBoxLayout();run=QPushButton(tr("Verificar"));run.setObjectName("primary");save=QPushButton(tr("Exportar HTML"));save.setEnabled(False);row.addWidget(run);row.addWidget(save);pdfsave=QPushButton(tr("Exportar PDF"));pdfsave.setEnabled(False);row.addWidget(pdfsave);l.addLayout(row)
    iti=QPushButton("ITI VALIDAR");iti.clicked.connect(lambda:QDesktopServices.openUrl(QUrl("https://validar.iti.gov.br/")));l.addWidget(iti)
    state={};timer=QTimer(d);timer.setInterval(100);revision=0
    def inputs():return tuple(x.text().strip() or None for x in files.values())
    def identity(args):
        result=[]
        for value in args:
            if not value:result.append(None);continue
            p=Path(value);st=p.stat();result.append((str(p.resolve()),st.st_size,st.st_mtime_ns,st.st_ctime_ns))
        return tuple(result)
    def invalidate(*_):
        nonlocal revision
        revision+=1;state.pop("result",None);state.pop("identity",None)
        save.setEnabled(False);pdfsave.setEnabled(False);details.clear();summary.clear();status.setText(tr("Arquivos alterados. Execute nova verificação."))
    for field in files.values():field.textChanged.connect(invalidate)
    online.toggled.connect(invalidate)
    def auto_zip():
        if files["zip"].text().strip() or not files["pdf"].text().strip():return
        try:
            from pypdf import PdfReader
            from editorial import valid_package_name
            path=Path(files["pdf"].text());record=json.loads(PdfReader(path).attachments["Pacote-evidencias.json"][0])
            name=record.get("arquivo","")
            if valid_package_name(name) and Path(name).name==name and (path.parent/name).is_file():files["zip"].setText(str(path.parent/name))
        except Exception:pass
    files["pdf"].editingFinished.connect(auto_zip)
    def check():
        if state.get("worker") and state["worker"].is_alive():return
        auto_zip();args=inputs();net=online.isChecked()
        if not any(args):status.setText(tr("Selecione os arquivos ou a pasta."));return
        if args[3] and any(args[:3]) or args[2] and not args[0]:
            status.setText(tr("Use pasta isoladamente; para verificar MP4 externo, selecione também o PDF."));return
        invalidate();scope=revision
        try:stamp=identity(args)
        except OSError as e:
            status.setText("Não foi possível acessar os arquivos selecionados.")
            details.setPlainText(str(e))
            return
        status.setText(tr("Conferindo integridade; aguarde…"));run.setEnabled(False)
        for w in [*files.values(),*pickers,online]:w.setEnabled(False)
        state.clear();state["scope"]=scope
        def work():
            try:
                if args[0]:result=verify_all(*args[:3],online=net)
                else:
                    path=Path(args[3] or args[1])
                    result={"verificacao_local":dossier.verify_bundle(path,online=net) if dossier.valid_name(path.name) and path.is_file() else organized.verify_presentation(path) if path.is_dir() else verify(path)}
                if identity(args)!=stamp:raise ValueError("Arquivos alterados durante a conferência.")
                result["entradas_verificadas"]={k:Path(v).name for k,v in zip(files,args) if v}
                state["result"]=result;state["identity"]=stamp
            except Exception as e:state["error"]=str(e) or type(e).__name__
        state["worker"]=threading.Thread(target=work,daemon=True);state["worker"].start();timer.start()
    def poll():
        if state["worker"].is_alive():return
        timer.stop();run.setEnabled(True)
        for w in [*files.values(),*pickers,online]:w.setEnabled(True)
        if state["scope"]!=revision:invalidate();return
        if "result" in state:
            result=state["result"];status.setText(tr("Conferência concluída. Confira o alcance de cada validação abaixo."))
            summary.setText(verification_summary(result))
            details.setPlainText(json.dumps(result,ensure_ascii=False,indent=2))
            # Directory trees may change without parent timestamps changing: do not export stale folder results.
            save.setEnabled(not bool(inputs()[3]));pdfsave.setEnabled(not bool(inputs()[3]))
        else:
            error=state["error"]
            status.setText(tr("Falha na conferência: ")+failure_message(error))
            details.setPlainText(error[:8000])
            summary.setText("Conferência interrompida. Consulte os detalhes técnicos antes de compartilhar o diagnóstico.")
    def export(as_pdf=False):
        try:
            if "result" not in state or identity(inputs())!=state.get("identity"):invalidate();return
            p=QFileDialog.getExistingDirectory(d,tr("Pasta para relatório de verificação"),str(Path(next(x for x in inputs() if x)).parent))
            if p:
                if identity(inputs())!=state.get("identity"):invalidate();return
                QMessageBox.information(d,"Evidence",str((export_verification_pdf if as_pdf else export_verification)(state["result"],p)))
        except Exception as e:invalidate();QMessageBox.critical(d,"Evidence",str(e))
    run.clicked.connect(check);save.clicked.connect(lambda:export());pdfsave.clicked.connect(lambda:export(True));timer.timeout.connect(poll)
    apply(d)
    return d

def result_dialog(parent,result):
    from PySide6.QtWidgets import QDialog,QVBoxLayout,QPlainTextEdit,QDialogButtonBox
    from audit import verification_summary
    d=QDialog(parent);d.setWindowTitle("Verificação do relatório")
    screen=parent.screen().availableGeometry()
    d.resize(min(780,screen.width()-40),min(580,screen.height()-60))
    layout=QVBoxLayout(d)
    summary=QPlainTextEdit(verification_summary(result));summary.setReadOnly(True)
    summary.setMaximumHeight(150);layout.addWidget(summary)
    details=QPlainTextEdit(json.dumps(result,ensure_ascii=False,indent=2));details.setReadOnly(True)
    layout.addWidget(details,1)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);buttons.rejected.connect(d.reject);layout.addWidget(buttons)
    return d.exec()

def main(smoke=False):
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QTimer
    from core import Lock
    from ui_theme import theme
    from language import configure
    lock=None
    try:
        from linux_support import state_dir
        if not smoke:lock=Lock(state_dir()/".app.lock")
        app=QApplication(sys.argv[:1]);configure(app);theme(app)
        d=dialog();d.show()
        if smoke:QTimer.singleShot(100,app.quit)
        return app.exec()
    finally:
        if lock:lock.close()

if __name__=="__main__":raise SystemExit(main("--smoke" in sys.argv))
