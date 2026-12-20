import argparse, ctypes, io, json, os, sys, time
from pathlib import Path
from core import VERSION, Session, verify, export_zip, atomic, now, Lock
import organized
def cli():
    p=argparse.ArgumentParser();p.add_argument("--version",action="version",version=VERSION);p.add_argument("--verify",type=Path);p.add_argument("--smoke",action="store_true");p.add_argument("--verificador",action="store_true");p.add_argument("--lang",choices=["pt","en"])
    a=p.parse_args()
    if a.lang:os.environ["EVIDENCE_LANG"]=a.lang
    if a.verificador:
        from verifier_gui import main
        return main(a.smoke)
    if a.verify:
        try:
            if a.verify.is_dir():print(organized.verify_presentation(a.verify))
            elif __import__("dossier").valid_name(a.verify.name):print(json.dumps(__import__("dossier").verify_bundle(a.verify),ensure_ascii=False,indent=2))
            else:print(verify(a.verify))
            return 0
        except Exception as e:print("FALHA:",e,file=sys.stderr);return 1
    return gui(a.smoke)
def gui(smoke=False):
    from PySide6.QtCore import Qt,QTimer,QRect,QPoint,QAbstractNativeEventFilter,QEventLoop
    from PySide6.QtGui import QPixmap,QImage,QPainter,QPen,QColor,QIcon
    from PySide6.QtWidgets import (QApplication,QWidget,QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QPlainTextEdit,
       QComboBox,QPushButton,QFileDialog,QMessageBox,QInputDialog,QListWidget,QFormLayout,QFrame,QCheckBox,QListWidgetItem,QDialogButtonBox,QProgressDialog)
    from PIL import ImageGrab
    from recording import bounds,Recorder,locate,requires_mp4,finalize_video
    from presentation import captures,acquisition,br
    from reports import publish
    import temporal, assinatura, finalizacao
    import threading
    from linux_support import state_dir
    index=state_dir()/"sessoes-v220.json"
    def known():
        try:return [Path(x) for x in json.loads(index.read_text(encoding="utf-8")) if isinstance(x,str)]
        except Exception:return []
    def remember(root):
        atomic(index,json.dumps(list(dict.fromkeys([str(x) for x in known()]+[str(root)])),ensure_ascii=False).encode())
    from ctypes import wintypes
    config=state_dir()/"preferences-v2.json"
    try:prefs=json.loads(config.read_text(encoding="utf-8"))
    except Exception:prefs={}
    from language import tr,apply
    os.environ.setdefault("EVIDENCE_LANG",prefs.get("language","pt"))
    class Region(QDialog):
        def __init__(self,image):
            super().__init__();self.setWindowTitle("Selecione a região · arraste e solte · Esc cancela")
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint);self.image=image;self.start=None;self.end=None;self.box=None
            raw=image.tobytes();self.pix=QPixmap.fromImage(QImage(raw,image.width,image.height,image.width*3,QImage.Format.Format_RGB888).copy())
            screen=QApplication.primaryScreen().availableGeometry();self.resize(min(screen.width()-60,image.width),min(screen.height()-100,image.height))
        def target(self):
            s=self.pix.size();s.scale(self.size(),Qt.AspectRatioMode.KeepAspectRatio)
            return QRect((self.width()-s.width())//2,(self.height()-s.height())//2,s.width(),s.height())
        def paintEvent(self,e):
            p=QPainter(self);p.fillRect(self.rect(),QColor("#182c40"));p.drawPixmap(self.target(),self.pix)
            if self.start is not None and self.end is not None:
                p.setPen(QPen(QColor("#e2a66f"),3));p.drawRect(QRect(self.start,self.end).normalized())
        def mousePressEvent(self,e):
            if e.button()==Qt.MouseButton.LeftButton and self.target().contains(e.position().toPoint()):
                self.start=e.position().toPoint();self.end=self.start;self.update()
        def mouseMoveEvent(self,e):
            if self.start is not None:self.end=e.position().toPoint();self.update()
        def mouseReleaseEvent(self,e):
            if self.start is None:return
            t=self.target();r=QRect(self.start,e.position().toPoint()).normalized().intersected(t)
            if r.width()<4 or r.height()<4:self.start=None;self.update();return
            self.box=(int((r.left()-t.left())*self.image.width/t.width()),int((r.top()-t.top())*self.image.height/t.height()),
                      min(self.image.width,round((r.right()+1-t.left())*self.image.width/t.width())),min(self.image.height,round((r.bottom()+1-t.top())*self.image.height/t.height())))
            self.accept()
    class Hotkeys(QAbstractNativeEventFilter):
        def __init__(self,owner):
            super().__init__();self.owner=owner;self.ids=[];self.xkeys=None
            self.xtimer=QTimer(owner);self.xtimer.timeout.connect(self.poll)
        def poll(self):
            if self.xkeys:self.xkeys.poll()
        def dispatch(self,i):
            if self.owner.web_active:return
            fn={1:lambda:self.owner.capture(False),2:lambda:self.owner.capture(True),3:self.owner.toggle,4:self.owner.end,5:self.owner.note}[i]
            QTimer.singleShot(0,fn)
        def register(self):
            if os.name!="nt":
                from linux_support import Hotkeys
                self.xkeys=Hotkeys(self.dispatch);self.xkeys.register();self.xtimer.start(50);return
            for i,vk in enumerate((0x78,0x79,0x7A,0x77,0x76),1): # F9,F10,F11,F8,F7
                if not ctypes.windll.user32.RegisterHotKey(None,i,0x4000|0x0002|0x0004,vk):
                    self.close();raise RuntimeError("Atalho Ctrl+Shift+F9/F10/F11/F8/F7 ocupado.")
                self.ids.append(i)
        def close(self):
            self.xtimer.stop()
            if self.xkeys:self.xkeys.close();self.xkeys=None
            if os.name=="nt":
                for i in self.ids:ctypes.windll.user32.UnregisterHotKey(None,i)
            self.ids=[]
        def nativeEventFilter(self,event_type,message):
            if os.name=="nt":
                m=wintypes.MSG.from_address(int(message))
                if m.message==0x0312 and m.wParam in self.ids:
                    if self.owner.web_active:return True,0
                    fn={1:lambda:self.owner.capture(False),2:lambda:self.owner.capture(True),3:self.owner.toggle,4:self.owner.end,5:self.owner.note}[m.wParam]
                    QTimer.singleShot(0,fn);return True,0
            return False,0
    def button(text,fn,accent=False):
        b=QPushButton(text);b.clicked.connect(fn)
        if accent:b.setObjectName("primary")
        return b
    class Bar(QWidget):
        def __init__(self,owner):
            super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.WindowStaysOnTopHint)
            self.owner=owner;self.setWindowTitle("Evidence · coleta ativa");self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            box=QVBoxLayout(self);self.status=QLabel("●  Sessão em andamento");self.status.setObjectName("live");box.addWidget(self.status)
            row=QHBoxLayout();self.print=button("Tela",lambda:owner.capture(False));self.region=button("Região",lambda:owner.capture(True))
            for b in (self.print,self.region,button("Web",owner.web_dialog),button("Observação",owner.note),button("Ocultar",owner.toggle),button("Encerrar",owner.end,True)):row.addWidget(b)
            box.addLayout(row);box.addWidget(QLabel("Ctrl+Shift+F9 Tela  ·  F10 Região  ·  F11 Barra  ·  F7 Nota  ·  F8 Encerrar"))
        def closeEvent(self,e):e.ignore();self.hide()
    class Window(QWidget):
        def __init__(self):
            super().__init__();self.setWindowTitle("Evidence "+VERSION);self.resize(900,745);self.s=None;self.rec=None;self.busy=False;self.web_active=False;self.anchors=None
            self.hot=Hotkeys(self);QApplication.instance().installNativeEventFilter(self.hot);self.bar=Bar(self)
            self.timer=QTimer(self);self.timer.timeout.connect(self.tick)
            l=QVBoxLayout(self);l.setContentsMargins(28,24,28,24);l.setSpacing(14)
            head=QLabel("Evidence  /  "+VERSION);head.setObjectName("heading");l.addWidget(head)
            l.addWidget(QLabel("Aquisição e preservação de evidências digitais  ·  Processamento local"))
            self.form=QWidget();f=QFormLayout(self.form);f.setVerticalSpacing(12)
            self.mode=QComboBox();self.mode.addItem("Capturas de tela","prints");self.mode.addItem("Gravação contínua (sem áudio)","video");self.mode.addItem("Sessão híbrida (sem áudio)","hibrido")
            self.mode.addItem("Páginas web (FreeTSA / arquivos web)","web");self.mode.setCurrentIndex(2)
            self.operator=QLineEdit(prefs.get("operator",""));self.case=QLineEdit();self.desc=QPlainTextEdit();self.desc.setPlaceholderText("O que será documentado?");self.desc.setMaximumHeight(95)
            self.dest=QLineEdit(prefs.get("dest",str(Path.home())));dr=QHBoxLayout();dr.addWidget(self.dest);dr.addWidget(button("Escolher…",self.choose))
            self.context=QCheckBox("Preservar também a tela integral ao capturar região");self.context.setChecked(prefs.get("context",False))
            self.mp4=QLabel("MP4 gerado automaticamente ao encerrar (sem áudio)");self.mp4.setToolTip("Reúne os segmentos MKV em um único MP4, sem recodificação. Os segmentos originais e seus hashes são preservados.")
            self.tsa=QCheckBox("Certificação temporal FreeTSA (internet)");self.tsa.setChecked(prefs.get("freetsa",True))
            self.ots=QCheckBox("Bitcoin / OpenTimestamps (opcional; pode demorar)");self.ots.setChecked(prefs.get("bitcoin_optional",False))
            self.ntp=QCheckBox("Consultar referências públicas de horário NTP");self.ntp.setChecked(prefs.get("ntp",True))
            self.sign=QCheckBox("Assinar PDF ao encerrar (FreeTSA; solicitar certificado)");self.sign.setChecked(prefs.get("sign",True))
            self.mode.currentIndexChanged.connect(lambda _:self.options())
            f.addRow("Modalidade",self.mode);f.addRow("Responsável",self.operator);f.addRow("Caso / processo",self.case);f.addRow("Finalidade",self.desc);f.addRow("Pasta do caso",dr);f.addRow("",self.context);f.addRow("",self.mp4);f.addRow("",self.tsa);f.addRow("",self.ots);f.addRow("",self.ntp);f.addRow("",self.sign);l.addWidget(self.form);self.options()
            warn=QLabel("A coleta abrange todos os monitores. Feche informações alheias ao caso. A ancoragem envia compromissos criptográficos, não imagens. Com FreeTSA e assinatura marcadas, o certificado será solicitado ao encerrar. Bitcoin é opcional.");warn.setWordWrap(True);warn.setObjectName("warning");l.addWidget(warn)
            self.startbtn=button("Iniciar sessão de coleta",self.start,True);l.addWidget(self.startbtn)
            self.status=QLabel("Pronto para iniciar.");self.status.setWordWrap(True);l.addWidget(self.status)
            self.history=QListWidget();l.addWidget(self.history,1)
            row=QHBoxLayout()
            self.recoverbtn=button("Recuperar sessão interrompida",self.recover)
            self.verifybtn=button("Verificar pasta / ZIP",self.verify_dialog)
            self.sealbtn=button("Central de sessões",self.central)
            self.oldseal=button("Selagem avulsa / anterior",self.seal_dialog)
            for b in (self.recoverbtn,self.verifybtn,self.sealbtn,self.oldseal):row.addWidget(b)
            l.addLayout(row)
            self.updatebtn=button("Verificar atualizações",self.check_updates)
            updates_row=QHBoxLayout();updates_row.addWidget(button("Verificar PDF sem dossiê",self.verify_pdf_standalone));updates_row.addWidget(button("Verificador independente",self.independent));updates_row.addWidget(self.updatebtn);l.addLayout(updates_row)
            tools_row=QHBoxLayout();tools_row.addWidget(button("Diagnóstico / dependências",self.diagnostics));tools_row.addWidget(button("Português / English",self.language));l.addLayout(tools_row)
            apply(self);apply(self.bar)
            self.update_active=False
            if not smoke:QTimer.singleShot(1500,lambda:self.check_updates(automatic=True))
        def language(self):
            if self.s or self.update_active:return
            choice,ok=QInputDialog.getItem(self,"Language / Idioma","Interface / Language",["Português","English"],0,False)
            if not ok:return
            lang="en" if choice=="English" else "pt"
            if lang==os.environ.get("EVIDENCE_LANG"):return
            settings={}
            try:settings=json.loads(config.read_text(encoding="utf-8"))
            except Exception:pass
            settings["language"]=lang;atomic(config,json.dumps(settings,ensure_ascii=False).encode())
            QMessageBox.information(self,"Evidence","Reabra o Evidence para aplicar o idioma. / Reopen Evidence to apply the language.")
        def diagnostics(self):
            from diagnostics import check
            state=check();dlg=QDialog(self);dlg.resize(750,440);dlg.setWindowTitle("Evidence — Diagnóstico")
            l=QVBoxLayout(dlg);details=QPlainTextEdit(json.dumps(state,ensure_ascii=False,indent=2));details.setReadOnly(True);l.addWidget(details)
            l.addWidget(button("Fechar / Close",dlg.accept));dlg.exec()
        def check_updates(self,automatic=False):
            if self.s or self.update_active or (automatic and QApplication.activeModalWidget()):return
            import updates
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl
            self.update_active=True
            self.updatebtn.setEnabled(False)
            self.startbtn.setEnabled(False)
            state={}
            def reset():
                self.update_active=False
                self.updatebtn.setEnabled(not bool(self.s))
                self.startbtn.setEnabled(not bool(self.s))
            def run():
                try:state["result"]=updates.check()
                except Exception as e:state["error"]=str(e)
            worker=threading.Thread(target=run,daemon=True);worker.start()
            def done():
                if worker.is_alive():QTimer.singleShot(150,done);return
                reset()
                if self.s or (automatic and QApplication.activeModalWidget()):return
                if "error" in state:
                    if not automatic:self.error("Não foi possível consultar versões: "+state["error"])
                    return
                new=state.get("result")
                if not new:
                    if not automatic:QMessageBox.information(self,"Atualizações","Você está usando a versão mais recente.")
                    return
                if not updates.authenticated_downloadable(new):
                    if not automatic and QMessageBox.question(self,"Atualização disponível","Versão "+new["versao"]+" disponível. Assinatura independente ou chave confiável indisponível. Instalação automática não autorizada. Abrir página oficial?")==QMessageBox.StandardButton.Yes:
                        QDesktopServices.openUrl(QUrl(new["url"]))
                    return
                if QMessageBox.question(self,"Atualização disponível","Evidence "+new["versao"]+" está disponível. Baixar, verificar e instalar agora? O Evidence será fechado e reaberto após a instalação. Seus dossiês e preferências serão preservados. O manifesto assinado e o SHA-256 serão conferidos; isso não substitui a assinatura de código do Windows.")!=QMessageBox.StandardButton.Yes:return
                self.download_update(new)
            QTimer.singleShot(150,done)
        def download_update(self,release):
            import updates
            if self.s or self.update_active:return
            self.update_active=True
            self.updatebtn.setEnabled(False)
            self.startbtn.setEnabled(False)
            cancelled=threading.Event()
            state={"done":0,"total":0}
            dialog=QProgressDialog("Baixando instalador oficial…","Cancelar",0,100,self)
            dialog.setWindowTitle("Atualização Evidence")
            dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
            dialog.setAutoClose(False);dialog.setAutoReset(False)
            dialog.canceled.connect(cancelled.set)
            dialog.setValue(0);dialog.show()
            def progress(done,total):state.update(done=done,total=total)
            def run():
                try:state["result"]=updates.download(release,progress=progress,cancelled=cancelled.is_set,require_signature=True)
                except Exception as e:state["error"]=str(e)
            worker=threading.Thread(target=run,daemon=True);worker.start()
            def reset():
                self.update_active=False
                self.updatebtn.setEnabled(not bool(self.s))
                self.startbtn.setEnabled(not bool(self.s))
            def done():
                if worker.is_alive():
                    if not cancelled.is_set() and state["total"]:dialog.setValue(min(99,int(state["done"]*100/state["total"])))
                    QTimer.singleShot(150,done);return
                dialog.hide()
                if cancelled.is_set():
                    if "result" in state:
                        import shutil
                        shutil.rmtree(state["result"][0].parent,ignore_errors=True)
                    reset();return
                if "error" in state:
                    reset();self.error("Atualização não instalada: "+state["error"]);return
                try:
                    exe,digest=state["result"]
                    updates.handoff(exe,digest)
                except Exception as e:
                    reset();self.error("Não foi possível iniciar a instalação: "+str(e));return
                self.update_active=False
                self.close()
            QTimer.singleShot(150,done)
        def options(self):
            self.context.setEnabled(self.mode.currentData() in ("prints","hibrido"));self.mp4.setVisible(requires_mp4(self.mode.currentData()))
        def error(self,e):QMessageBox.critical(self,"Evidence",str(e))
        def choose(self):
            p=QFileDialog.getExistingDirectory(self,"Pasta do caso",self.dest.text())
            if p:self.dest.setText(p)
        def start(self):
            if self.s or self.update_active:return
            mode=self.mode.currentData()
            try:
                rect=bounds() if mode!="web" else None; dest=Path(self.dest.text())
                if requires_mp4(mode):locate()
                if not dest.is_dir():raise ValueError("Selecione uma pasta de destino existente.")
                if not self.operator.text().strip():raise ValueError("Informe o responsável.")
                if QMessageBox.question(self,"Confirmar coleta","Iniciar sessão de páginas web? Nenhuma URL será enviada sem confirmação." if mode=="web" else "A sessão pode captar informações de todos os monitores. Iniciar agora?")!=QMessageBox.StandardButton.Yes:return
                if mode!="web":self.hot.register()
                atomic(config,json.dumps({"language":os.environ.get("EVIDENCE_LANG","pt"),"operator":self.operator.text(),"dest":str(dest),"context":self.context.isChecked(),"freetsa":self.tsa.isChecked(),"bitcoin_optional":self.ots.isChecked(),"ntp":self.ntp.isChecked(),"sign":self.sign.isChecked()},ensure_ascii=False).encode())
                self.s=Session.create(dest,mode,self.case.text(),self.operator.text(),self.desc.toPlainText(),rect,organized=True)
                if self.tsa.isChecked() or self.ots.isChecked() or self.ntp.isChecked():
                    self.anchors=temporal.Anchors(self.s.root,self.ots.isChecked(),self.ntp.isChecked(),dual=self.tsa.isChecked());self.anchors.mark(self.s,"inicio")
                self.rec=Recorder(self.s,rect) if requires_mp4(mode) else None
                self.history.clear();self.form.setEnabled(False);self.startbtn.setEnabled(False);self.recoverbtn.setEnabled(False);self.verifybtn.setEnabled(False);self.sealbtn.setEnabled(False);self.oldseal.setEnabled(False);self.updatebtn.setEnabled(False)
                self.bar.print.setEnabled(mode in ("prints","hibrido"));self.bar.region.setEnabled(mode in ("prints","hibrido"))
                self.bar.resize(550,105);self.bar.move(QApplication.primaryScreen().availableGeometry().topLeft()+QPoint(15,15))
                self.hide();self.bar.show()
                self.busy=True
                QTimer.singleShot(450,self.start_recording)
            except Exception as e:
                if self.s:
                    try:self.s.event("falha_gravacao",motivo=str(e));self.s.close()
                    finally:self.s=None
                if self.anchors:self.anchors.close();self.anchors=None
                self.hot.close();self.error(e)
        def start_recording(self):
            try:
                if self.rec:self.rec.start()
                self.timer.start(1000);self.busy=False;self.tick()
                if self.mode.currentData()=="web":self.web_dialog()
            except Exception as e:
                self.busy=False;self.s.event("falha_gravacao",motivo=str(e));self.error(e);self.end()
        def tick(self):
            if not self.s or self.busy:return
            try:
                if self.rec and not self.rec.closed:
                    if self.rec.proc.poll() is not None:self.rec.stop(False)
                    else:self.rec.collect()
                if self.anchors:self.anchors.tick(self.s)
                es=self.s.events;elapsed=int((time.monotonic_ns()-self.s.start_ns)/1e9)
                count=len(captures(es))
                recording=(" · vídeo ativo (processo)" if not self.rec.closed else " · vídeo encerrado / verifique ocorrências") if self.rec else ""
                self.bar.status.setText(f"●  {elapsed//60:02d}:{elapsed%60:02d}  ·  {count} captura(s)"+recording)
            except Exception as e:
                self.timer.stop()
                try:self.s.event("falha_gravacao",motivo=str(e))
                except Exception:pass
                self.error(e);
                if self.web_active:
                    current=QApplication.activeModalWidget()
                    if current:current.reject()
                else:self.end()
        def toggle(self):
            if not self.s or self.busy:return
            self.bar.setVisible(not self.bar.isVisible())
        def capture(self,region):
            if not self.s or self.busy or self.mode.currentData() not in ("prints","hibrido"):return
            self.busy=True;was=self.bar.isVisible();self.bar.hide()
            QTimer.singleShot(350,lambda:self.perform_capture(region,was))
        def perform_capture(self,region,was):
            try:
                instant=now();mono=time.monotonic_ns()-self.s.start_ns
                if os.name=="nt":
                    im=ImageGrab.grab(all_screens=True).convert("RGB");method="Windows GDI via Pillow ImageGrab"
                else:
                    from linux_support import display_name
                    im=ImageGrab.grab(xdisplay=display_name()).convert("RGB");method="X11 via Pillow ImageGrab"
                size=im.size;box=None
                if region:
                    d=Region(im)
                    if not d.exec():self.s.event("falha_captura",motivo="Seleção cancelada");return
                    box=d.box
                    context_seq=None
                    if self.context.isChecked():
                        full=io.BytesIO();im.save(full,format="PNG")
                        ev=self.s.capture(full.getvalue(),papel="contexto",metodo=method,captura=instant,
                                          monotonico_aquisicao_ns=mono,tela_px=list(size),regiao_px=None,dimensoes_px=list(size))
                        context_seq=ev["seq"]
                    im=im.crop(box)
                else:context_seq=None
                out=io.BytesIO();im.save(out,format="PNG")
                capture_event=self.s.capture(out.getvalue(),metodo=method,captura=instant,monotonico_aquisicao_ns=mono,
                               tela_px=list(size),regiao_px=list(box) if box else None,dimensoes_px=list(im.size),contexto_seq=context_seq,papel="principal")
                if self.anchors and (self.tsa.isChecked() or self.ots.isChecked()):self.anchors.mark_capture(self.s)
            except Exception as e:
                self.s.event("falha_captura",motivo=str(e));self.error(e)
            finally:
                self.busy=False
                if was:self.bar.show()
                self.tick()
        def web_dialog(self):
            if not self.s or self.busy or self.web_active:return
            import web_evidence as web
            dlg=QDialog(self.bar);dlg.setWindowTitle("Preservação de páginas web");dlg.resize(620,300)
            dlg.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
            layout=QVBoxLayout(dlg);hint=QLabel("Captura remota envia somente a URL pública à FreeTSA. Nunca informe links privados, credenciais ou tokens. Arquivos importados não são certificados na origem.");hint.setWordWrap(True);layout.addWidget(hint)
            url=QLineEdit();url.setPlaceholderText("https://…");layout.addWidget(url)
            slow=QCheckBox("Aguardar renderização adicional (mais lento)");layout.addWidget(slow)
            metadata=QCheckBox("Consultar também HTTP/TLS diretamente (HEAD, sem seguir redirecionamentos)");layout.addWidget(metadata)
            info=QLabel("");info.setWordWrap(True);layout.addWidget(info)
            def perform():
                try:
                    address=url.text().strip();web.public_url(address,resolve=False)
                    if QMessageBox.question(dlg,"Enviar URL à FreeTSA","A URL abaixo será enviada a um serviço externo público:\n"+address+"\nConfirma?")!=QMessageBox.StandardButton.Yes:return
                    self.busy=True
                    # Read Qt controls on GUI thread, not in the worker.
                    slow_value=slow.isChecked();meta_value=metadata.isChecked()
                    def job():
                        result=web.remote_collect(self.s,address,slow_value)
                        if meta_value:
                            try:web.collect_metadata(self.s,address)
                            except Exception as e:self.s.event("web_aviso",motivo="HTTP/TLS: "+str(e))
                        return result
                    result=self.run_job(dlg,job)
                    if self.anchors and (self.tsa.isChecked() or self.ots.isChecked()):self.anchors.mark_capture(self.s)
                    info.setText("PDF preservado. Verificação: "+result["estado"]+"; carimbo independente integral: "+("conferido" if result["timestamp_independente"] else "não conferido"))
                except Exception as e:info.setText("Falha: "+str(e))
                finally:self.busy=False
            def local_page():
                try:
                    address=url.text().strip();web.public_url(address,resolve=False)
                    if QMessageBox.question(dlg,"Captura integral local","Abrir a URL pública em perfil de navegador temporário e isolado (sem login)?")!=QMessageBox.StandardButton.Yes:return
                    self.busy=True
                    self.run_job(dlg,lambda:web.collect_full_page(self.s,address))
                    if self.anchors and (self.tsa.isChecked() or self.ots.isChecked()):self.anchors.mark_capture(self.s)
                    info.setText("Imagem integral e metadados preservados na sessão local.")
                except Exception as e:info.setText("Falha: "+str(e))
                finally:self.busy=False
            def import_web():
                paths=QFileDialog.getOpenFileNames(dlg,"Importar arquivos preservados por SingleFile / Webrecorder","","Arquivos web (*.html *.htm *.wacz)")[0]
                if not paths:return
                self.busy=True
                try:
                    self.run_job(dlg,lambda:[web.import_archive(self.s,p) for p in paths])
                    info.setText(f"{len(paths)} arquivo(s) importado(s), sem execução do conteúdo.")
                except Exception as e:info.setText("Falha: "+str(e))
                finally:self.busy=False
            layout.addWidget(button("Capturar URL remota (FreeTSA)",perform,True));layout.addWidget(button("Capturar página integral (navegador local)",local_page));layout.addWidget(button("Importar HTML / WACZ",import_web));layout.addWidget(button("Voltar à sessão",dlg.accept))
            # Prevent global hotkeys and session finalization while this dialog is open.
            apply(dlg);self.web_active=True
            try:dlg.exec()
            finally:self.web_active=False;self.busy=False;self.tick()
        def note(self):
            if not self.s or self.busy:return
            self.busy=True;was=self.bar.isVisible();self.bar.hide()
            try:
                dlg=QDialog(None,Qt.WindowType.Dialog|Qt.WindowType.WindowStaysOnTopHint)
                dlg.setWindowTitle("Evidence · Registrar observação")
                dlg.setWindowModality(Qt.WindowModality.ApplicationModal);dlg.resize(580,350)
                layout=QVBoxLayout(dlg);title=QLabel("Observação do operador");title.setStyleSheet("font-size:20pt;font-weight:700");layout.addWidget(title)
                layout.addWidget(QLabel("O texto será registrado na cadeia de eventos."))
                field=QPlainTextEdit();field.setPlaceholderText("Descreva o fato observado…");layout.addWidget(field,1)
                assoc=QComboBox();last=captures(self.s.events)
                if last:assoc.addItem("Última captura realizada","ultima")
                if self.mode.currentData()!="video":assoc.addItem("Próxima captura","proxima")
                assoc.addItem("Sessão em geral","sessao")
                if not last:assoc.setCurrentIndex(assoc.count()-1)
                layout.addWidget(QLabel("Vincular à:"));layout.addWidget(assoc)
                buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
                buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Registrar")
                buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
                field.textChanged.connect(lambda:buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(field.toPlainText().strip())))
                buttons.accepted.connect(dlg.accept);buttons.rejected.connect(dlg.reject);layout.addWidget(buttons)
                def foreground():
                    dlg.raise_();dlg.activateWindow();field.setFocus()
                QTimer.singleShot(0,foreground)
                if dlg.exec():
                    scope=assoc.currentData()
                    self.s.event("observacao",texto=field.toPlainText().strip(),vinculo=scope,captura_seq=last[-1]["seq"] if scope=="ultima" else None)
            except Exception as e:self.error(e)
            finally:
                self.busy=False
                if was:self.bar.show()
                self.tick()
        def review(self,s):
            es=captures(s.events)
            if not es:return []
            dlg=QDialog(self);dlg.setWindowTitle("Selecionar registros para o relatório");dlg.resize(720,530)
            layout=QVBoxLayout(dlg);label=QLabel("Selecione as imagens que deseja destacar no PDF e HTML. Todas as capturas originais, inclusive as não selecionadas, permanecerão no dossiê e no ZIP.")
            label.setWordWrap(True);layout.addWidget(label)
            li=QListWidget();li.setIconSize(__import__("PySide6.QtCore",fromlist=["QSize"]).QSize(125,80));layout.addWidget(li)
            for i,e in enumerate(es,1):
                d=e["dados"]; item=QListWidgetItem(f"Captura {i:02d} · "+("Região" if d.get("regiao_px") else "Tela integral")+" · "+br(acquisition(e)))
                item.setData(Qt.ItemDataRole.UserRole,e["seq"]);item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked);item.setIcon(QIcon(str(s.root/d["arquivo"])));li.addItem(item)
            buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
            buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Gerar relatório")
            buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Incluir todas")
            buttons.accepted.connect(dlg.accept);buttons.rejected.connect(dlg.reject);layout.addWidget(buttons)
            if not dlg.exec():return [e["seq"] for e in es]
            return [li.item(i).data(Qt.ItemDataRole.UserRole) for i in range(li.count()) if li.item(i).checkState()==Qt.CheckState.Checked]
        def run_job(self,parent,fn):
            progress=QProgressDialog("Conferindo registros; aguarde…","",0,0,parent)
            progress.setWindowTitle("Evidence");progress.setWindowModality(Qt.WindowModality.ApplicationModal)
            progress.setCancelButton(None);progress.setWindowFlag(Qt.WindowType.WindowCloseButtonHint,False)
            progress.setMinimumDuration(0);progress.show()
            state={}
            def work():
                try:state["result"]=fn()
                except Exception as e:state["error"]=e
            worker=threading.Thread(target=work);worker.start()
            loop=QEventLoop();ticker=QTimer()
            ticker.timeout.connect(lambda:loop.quit() if not worker.is_alive() else None);ticker.start(150)
            loop.exec();ticker.stop();worker.join();progress.close()
            if "error" in state:raise state["error"]
            return state["result"]
        def end(self):
            if not self.s or self.busy or self.web_active:return
            self.busy=True;self.timer.stop();self.bar.hide();self.hot.close();self.show();self.status.setText("Finalizando mídias e relatórios…");QApplication.processEvents()
            s=self.s
            try:
                if self.rec and self.rec.proc and not self.rec.closed:self.rec.stop()
                s.event("fim_coleta")
                if self.anchors:self.anchors.mark(s,"fim")
                video_result=self.run_job(self,lambda:finalize_video(s)) if requires_mp4(s.events[0]["dados"]["modo"]) else {"estado":"nao_aplicavel"}
                s.event("selecao_relatorio",capturas_seq=self.review(s))
                for n in __import__("core").entries(s.root):
                    if n not in s.registered() and n not in (".lock","Eventos.jsonl"):s.register(n,"artefato_recuperado",observacao="Arquivo sem evento anterior")
                s.event("selagem_planejada",assinatura=self.sign.isChecked(),ots=self.ots.isChecked(),ntp=self.ntp.isChecked(),rfc3161=self.tsa.isChecked())
                s.event("encerramento")
                extra="";seal=None
                if video_result["estado"]=="falha":
                    extra+="\nATENÇÃO: MP4 não gerado. Segmentos originais preservados na auditoria. Motivo: "+video_result["motivo"]
                elif video_result["estado"]=="gerado":
                    extra+="\nVídeo MP4 consolidado e preservado."
                if self.anchors:
                    try:self.run_job(self,self.anchors.close)
                    except Exception as e:extra+="\nConsulta temporal incompleta: "+str(e)
                    finally:self.anchors=None
                status=publish(s);z=export_zip(s.root)
                organized.present(s.root,seal)
                remember(s.root)
                try:
                    self.status.setText("Coleta preservada. Preparando certificação e emissão…");QApplication.processEvents()
                    result=finalizacao.after_collection(s.root,self.tsa.isChecked(),self.ots.isChecked(),self.sign.isChecked(),assinatura.choose,lambda fn:self.run_job(self,fn))
                    if result["estado"]=="emitido":extra+="\nPDF assinado e ZIP emitidos: "+str(result["pdf"])
                    elif result["estado"]=="adiado":extra+="\nAssinatura adiada. Emita posteriormente na Central de sessões."
                    elif self.tsa.isChecked() or self.ots.isChecked():extra+="\nColeta preservada. Emissão posterior disponível na Central."
                    elif self.sign.isChecked():extra+="\nSem ancoragem externa solicitada; assinatura avulsa disponível."
                except Exception as e:extra+="\nColeta preservada. Emissão pendente; tente novamente na Central: "+str(e)
                folder=organized.outer(s.root) or s.root
                self.status.setText(status+"\n"+str(folder)+extra);QMessageBox.information(self,"Sessão preservada",str(folder)+"\nDocumentos principais na raiz; arquivos técnicos em Auditoria."+extra)
            except Exception as e:
                self.status.setText("Sessão não publicada integralmente. Use Recuperar ou Verificar: "+str(s.root));self.error(e)
            finally:
                if self.rec and self.rec.proc and self.rec.proc.poll() is None:
                    self.rec.proc.kill();self.rec.proc.wait()
                if self.anchors:
                    try:self.anchors.close()
                    except Exception:pass
                    self.anchors=None
                s.close();self.s=None;self.rec=None;self.busy=False
                self.form.setEnabled(True);self.startbtn.setEnabled(True);self.recoverbtn.setEnabled(True);self.verifybtn.setEnabled(True);self.sealbtn.setEnabled(True);self.oldseal.setEnabled(True);self.updatebtn.setEnabled(True)
                for ev in s.events:self.history.addItem(f'{ev["local"][11:23]}  ·  {ev["tipo"]}')
        def recover(self):
            path=QFileDialog.getExistingDirectory(self,"Selecione pasta EV-… interrompida",self.dest.text())
            if not path:return
            s=None
            try:
                s=Session.recover(organized.original(path));status=publish(s);z=export_zip(s.root);organized.present(s.root);remember(s.root);self.status.setText(status+"\n"+str(organized.outer(s.root) or s.root))
            except Exception as e:self.error(e)
            finally:
                if s:s.close()
        def central(self):
            dlg=QDialog(self);dlg.setWindowTitle("Central de sessões — Evidence");dlg.resize(900,600)
            layout=QVBoxLayout(dlg)
            label=QLabel("Selecione uma sessão. FreeTSA permite emissão assinada sem Bitcoin. A blockchain é opcional.");label.setWordWrap(True);layout.addWidget(label)
            li=QListWidget();layout.addWidget(li,1)
            details=QPlainTextEdit();details.setReadOnly(True);details.setMaximumHeight(200);layout.addWidget(details)
            def fill():
                current=li.currentItem();prior=current.data(Qt.ItemDataRole.UserRole) if current else None
                li.clear()
                for r in known():
                    if not r.is_dir():continue
                    try:
                        state=finalizacao.status(r)
                        acquired,emissions=finalizacao.session_versions(r)
                        versions=", ".join(sorted({e.get("versao_emissao","Anterior à 2.4.1 (não registrada)") for e in emissions})) or "Ainda não emitido"
                        state+=f"\nAquisição {acquired} | Emissão {versions}"
                    except Exception as e:state="Erro: "+str(e)
                    item=QListWidgetItem(r.name+" · "+state+"\n"+str(organized.outer(r) or r));item.setData(Qt.ItemDataRole.UserRole,str(r));li.addItem(item)
                    if str(r)==prior:li.setCurrentItem(item)
                if li.currentRow()<0 and li.count():li.setCurrentRow(0)
            def selected():
                item=li.currentItem()
                if not item:raise ValueError("Selecione uma sessão.")
                return Path(item.data(Qt.ItemDataRole.UserRole))
            def show_details():
                try:
                    p=finalizacao.collection_progress(selected())
                    acquired,emissions=finalizacao.session_versions(selected())
                    details.setPlainText("FreeTSA: "+{"verificado_rfc3161":"Conferido","sem_comprovante":"Sem comprovante","sem_compromisso":"Sem compromisso","invalido_ou_indisponivel":"Inválido ou indisponível","erro":"Erro"}.get(p.get("rfc3161"),"Sem compromisso")+"\nBitcoin: "+p.get("bitcoin_texto","Não consultado")+"\nAssinatura: "+(str(len(emissions))+" emissão(ões) registrada(s); use Verificar PDF" if emissions else "Ainda não emitida")+"\n"+p.get("detalhes",""))
                except Exception as e:details.setPlainText(str(e))
            li.currentItemChanged.connect(lambda *_:show_details())
            def add():
                path=QFileDialog.getExistingDirectory(dlg,"Selecione dossiê existente",self.dest.text())
                if path:
                    try:r=organized.original(path);verify(r);remember(r);fill()
                    except Exception as e:self.error(e)
            def run_job(fn):return self.run_job(dlg,fn)
            def update(bitcoin=False):
                try:
                    r=selected()
                    if QMessageBox.question(dlg,"Consulta externa","Consultar Bitcoin e OpenTimestamps? Pode demorar." if bitcoin else "Atualizar somente FreeTSA (sem Bitcoin)?")==QMessageBox.StandardButton.Yes:
                        dlg.setEnabled(False);label.setText("Consultando provedores externos…");QApplication.processEvents()
                        res=run_job(lambda:finalizacao.refresh(r,True,bitcoin=bitcoin));fill();label.setText("Consulta concluída. "+finalizacao.status(r))
                except Exception as e:self.error(e)
                finally:dlg.setEnabled(True)
            def emit(mode):
                try:
                    r=selected()
                    if mode=="bitcoin" and finalizacao.collection_progress(r)["estado"]!=finalizacao.READY:
                        QMessageBox.information(dlg,"Emissão complementar",finalizacao.collection_progress(r)["texto"]);return
                    if mode=="imediato" and QMessageBox.question(dlg,"Emissão FreeTSA","Conferir ou solicitar carimbo FreeTSA e assinar o PDF agora? Somente o hash será enviado.")!=QMessageBox.StandardButton.Yes:return
                    thumb=assinatura.choose()
                    if not thumb:return
                    dlg.setEnabled(False);label.setText("Conferindo, incorporando registros técnicos e assinando…");QApplication.processEvents()
                    pdf=run_job(lambda:finalizacao.finalize(r,thumb,mode=mode));fill();label.setText("PDF assinado publicado. "+finalizacao.status(r));QMessageBox.information(dlg,"PDF emitido",str(pdf)+"\nO comprovante externo do próprio PDF assinado será consultado separadamente. Atualize a Central.")
                except Exception as e:self.error(e)
                finally:dlg.setEnabled(True)
            def check():
                try:
                    r=selected();folder=organized.outer(r) or r.parent
                    path=QFileDialog.getOpenFileName(dlg,"Relatório definitivo",str(folder),"PDF (*.pdf)")[0]
                    if path:
                        network=QMessageBox.question(dlg,"Verificação","Conferir também Bitcoin via fontes públicas? (opcional)")==QMessageBox.StandardButton.Yes
                        res=run_job(lambda:finalizacao.verify_final(r,path,network));QMessageBox.information(dlg,"Verificação",json.dumps(res,ensure_ascii=False,indent=2))
                except Exception as e:self.error(e)
            row=QHBoxLayout()
            for b in (button("Adicionar dossiê",add),button("Atualizar FreeTSA",lambda:update(False)),button("Emitir PDF (FreeTSA)",lambda:emit("imediato"),True),button("Verificar PDF",check)):row.addWidget(b)
            layout.addLayout(row)
            optional=QHBoxLayout();optional.addWidget(QLabel("Bitcoin (opcional)"));optional.addWidget(button("Consultar Bitcoin",lambda:update(True)));optional.addWidget(button("Complementar Bitcoin",lambda:emit("bitcoin")));layout.addLayout(optional)
            fill();dlg.exec()
        def seal_dialog(self):
            path=QFileDialog.getExistingDirectory(self,"Pasta original do dossiê",self.dest.text())
            if not path:return
            root=organized.original(path)
            choices=["Criar novo selo (assinar e/ou ancorar)","Atualizar / reenviar comprovantes OTS","Verificar selo complementar"]
            op,ok=QInputDialog.getItem(self,"Integridade externa","Operação",choices,0,False)
            if not ok:return
            try:
                verify(root)
                if op==choices[0]:
                    thumb=assinatura.choose() if QMessageBox.question(self,"Assinatura","Selecionar certificado digital?")==QMessageBox.StandardButton.Yes else None
                    online=QMessageBox.question(self,"OpenTimestamps","Enviar compromisso criptográfico aos servidores públicos?")==QMessageBox.StandardButton.Yes
                    seal=temporal.final_seal(root,online,thumb);z=temporal.export_supplement(root);organized.present(root,seal)
                    result=json.loads((seal/"Resultado.json").read_bytes())
                    QMessageBox.information(self,"Selo complementar",str(z)+"\n"+json.dumps(result,ensure_ascii=False,indent=2))
                elif op==choices[1]:
                    result=temporal.upgrade(root);z=temporal.export_supplement(root)
                    QMessageBox.information(self,"Comprovantes",str(z)+"\n"+json.dumps(result,ensure_ascii=False,indent=2))
                else:
                    folder=QFileDialog.getExistingDirectory(self,"Selecione a pasta Selo-…",str(temporal.supplement(root)))
                    if not folder:return
                    online=QMessageBox.question(self,"Bitcoin","Verificar também no cliente OTS (Bitcoin Core necessário)?")==QMessageBox.StandardButton.Yes
                    result=temporal.verify_seal(root,folder,online)
                    QMessageBox.information(self,"Verificação",json.dumps(result,ensure_ascii=False,indent=2))
            except Exception as e:self.error(e)
        def independent(self):
            if self.s or self.update_active:return
            from verifier_gui import dialog
            dialog(self).exec()
        def verify_pdf_standalone(self):
            if self.s or self.update_active:return
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl
            import editorial
            path=QFileDialog.getOpenFileName(self,"Verificar relatório assinado",self.dest.text(),"PDF (*.pdf)")[0]
            if not path:return
            network=QMessageBox.question(self,"Verificação","Consultar também Bitcoin (se houver comprovante)? A verificação FreeTSA é local.")==QMessageBox.StandardButton.Yes
            try:
                result=finalizacao.verify_embedded(path,network)
                if "pacote_evidencias" in result and QMessageBox.question(self,"Pacote de evidências","Conferir também o ZIP vinculado à assinatura do PDF?")==QMessageBox.StandardButton.Yes:
                    archive=QFileDialog.getOpenFileName(self,"Selecionar ZIP correspondente",str(Path(path).parent),"ZIP (*.zip)")[0]
                    if archive:result["arquivos_originais"]=finalizacao.verify_pair(archive,result["pacote_evidencias"],__import__("pypdf").PdfReader(path).attachments["SHA256SUMS.txt"][0])
                dlg=QDialog(self);dlg.setWindowTitle("Verificação independente do relatório");dlg.resize(760,580)
                layout=QVBoxLayout(dlg);layout.addWidget(QLabel("Assinatura e registros internos — conferência criptográfica concluída"))
                details=QPlainTextEdit(json.dumps(result,ensure_ascii=False,indent=2));details.setReadOnly(True);layout.addWidget(details)
                row=QHBoxLayout()
                for title,url in [("ITI VALIDAR",editorial.ITI),("FreeTSA Verify",editorial.FREETSA),("OpenTimestamps",editorial.OTS)]:
                    row.addWidget(button(title,lambda checked=False,u=url:QDesktopServices.openUrl(QUrl(u))))
                layout.addLayout(row);layout.addWidget(QLabel("Os sites externos são opcionais; nenhum documento é enviado automaticamente."))
                dlg.exec()
            except Exception as e:self.error(e)
        def verify_dialog(self):
            choice=QMessageBox.question(self,"Verificar","Verificar arquivo ZIP? Não = selecionar pasta.",QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No|QMessageBox.StandardButton.Cancel)
            if choice==QMessageBox.StandardButton.Cancel:return
            p=QFileDialog.getOpenFileName(self,"ZIP",self.dest.text(),"ZIP (*.zip)")[0] if choice==QMessageBox.StandardButton.Yes else QFileDialog.getExistingDirectory(self,"Pasta",self.dest.text())
            if p:
                try:
                    if __import__("dossier").valid_name(Path(p).name):
                        result=json.dumps(__import__("dossier").verify_bundle(p),ensure_ascii=False,indent=2)
                    else:result=organized.verify_presentation(p) if Path(p).is_dir() else verify(p)
                    QMessageBox.information(self,"Verificação",result)
                except Exception as e:self.error(e)
        def closeEvent(self,e):
            if self.update_active:e.ignore();return
            if self.s:e.ignore();self.end()
            else:self.hot.close();e.accept();QApplication.instance().quit()
    if os.name=="nt":
        try:ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OscarKruger.Evidence")
        except Exception:pass
    app=QApplication(sys.argv[:1])
    icon=Path(__file__).with_name("Evidence.ico")
    if icon.is_file():app.setWindowIcon(QIcon(str(icon)))
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setStyleSheet("""
    QWidget { background:#f3f5f7; color:#18354c; font: 11pt 'Segoe UI'; }
    QLabel#heading { font-size:28pt; font-weight:700; color:#18354c; }
    QLabel#warning { background:#f8eee4; border:1px solid #d6ad8d; padding:9px; border-radius:6px; }
    QLabel#live { color:#ad3636; font-weight:700; font-size:13pt; }
    QLineEdit,QPlainTextEdit,QComboBox,QListWidget { background:white; border:1px solid #b9c7d1; border-radius:5px; padding:7px; selection-background-color:#a66a42; }
    QPushButton { background:white; border:1px solid #b9c7d1; border-radius:5px; padding:9px 15px; font-weight:600; }
    QPushButton:hover { border-color:#a66a42; background:#f8eee4; }
    QPushButton#primary { background:#18354c; color:white; border:1px solid #18354c; padding:12px; }
    QPushButton:disabled { color:#8b97a0; background:#e2e6e9; }
    """)
    lock=None
    try:
        if not smoke:lock=Lock(state_dir()/".app.lock")
        w=Window();w.show()
        if smoke:QTimer.singleShot(80,app.quit)
        return app.exec()
    except Exception as e:
        QMessageBox.critical(None,"Evidence",str(e));return 1
    finally:
        if lock:lock.close()
if __name__=="__main__":sys.exit(cli())
