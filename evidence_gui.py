import argparse, ctypes, io, json, os, sys, time
from pathlib import Path
from core import VERSION, Session, verify, export_zip, atomic, now, Lock
import organized
def cli():
    p=argparse.ArgumentParser();p.add_argument("--version",action="version",version=VERSION);p.add_argument("--verify",type=Path);p.add_argument("--smoke",action="store_true");p.add_argument("--verificador",action="store_true");p.add_argument("--lang",choices=["pt","en"],help=argparse.SUPPRESS)
    a=p.parse_args()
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
def gui(smoke=False, test_hook=None):
    from PySide6.QtCore import Qt,QTimer,QRect,QPoint,QAbstractNativeEventFilter,QEventLoop
    from PySide6.QtGui import QPixmap,QImage,QPainter,QPen,QColor,QIcon
    from PySide6.QtWidgets import (QApplication,QWidget,QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QPlainTextEdit,
       QComboBox,QPushButton,QFileDialog,QMessageBox,QInputDialog,QListWidget,QFormLayout,QFrame,QCheckBox,QListWidgetItem,QDialogButtonBox,QProgressDialog,QScrollArea,QStackedWidget,QButtonGroup,QToolButton,QSystemTrayIcon,QMenu,QStyle,QGridLayout,QLayout)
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
    from language import tr,apply,configure
    from ui_theme import theme,open_local
    import shutil
    class Region(QDialog):
        def __init__(self,image):
            super().__init__();self.setWindowTitle(tr("Selecionar região"))
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint);self.image=image;self.start=None;self.end=None;self.box=None;self.dragging=False;self.zoom=1.;self.offset=QPoint()
            raw=image.tobytes();self.pix=QPixmap.fromImage(QImage(raw,image.width,image.height,image.width*3,QImage.Format.Format_RGB888).copy())
            screen=QApplication.primaryScreen().availableGeometry();self.setGeometry(screen)
            self.help=QLabel(tr("Arraste · roda: zoom · setas: mover · Enter: confirmar · Esc: cancelar"),self)
            self.help.setStyleSheet("background:#18354c;color:white;padding:8px;")
            self.confirm=button("Confirmar região",self.confirm_box,True);self.confirm.setParent(self);self.confirm.setEnabled(False)
            self.cancel=button("Cancelar",self.reject);self.cancel.setParent(self)
            for control in (self.confirm,self.cancel):
                control.setAutoDefault(False);control.setDefault(False);control.installEventFilter(self)
        def eventFilter(self,obj,e):
            from PySide6.QtCore import QEvent
            if e.type()==QEvent.Type.KeyPress and e.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter):
                self.confirm_box();return True
            return super().eventFilter(obj,e)
        def resizeEvent(self,e):
            self.help.setGeometry(10,8,max(100,self.width()-270),38)
            self.confirm.setGeometry(self.width()-250,8,145,38);self.cancel.setGeometry(self.width()-100,8,90,38)
        def target(self):
            s=self.pix.size();s.scale(self.width(),max(1,self.height()-55),Qt.AspectRatioMode.KeepAspectRatio)
            w=max(1,round(s.width()*self.zoom));h=max(1,round(s.height()*self.zoom))
            return QRect((self.width()-w)//2+self.offset.x(),55+(self.height()-55-h)//2+self.offset.y(),w,h)
        def paintEvent(self,e):
            p=QPainter(self);p.fillRect(self.rect(),QColor("#182c40"));p.drawPixmap(self.target(),self.pix)
            if self.start is not None and self.end is not None:
                r=QRect(self.start,self.end).normalized().intersected(self.target())
                mask=QColor(0,0,0,105);area=self.rect()
                for band in (QRect(0,55,self.width(),max(0,r.top()-55)),QRect(0,r.bottom()+1,self.width(),max(0,self.height()-r.bottom()-1)),QRect(0,r.top(),max(0,r.left()),r.height()),QRect(r.right()+1,r.top(),max(0,self.width()-r.right()-1),r.height())):
                    p.fillRect(band,mask)
                p.setPen(QPen(QColor("#e2a66f"),3));p.drawRect(r)
        def wheelEvent(self,e):
            before=self.target();point=e.position().toPoint()
            x=(point.x()-before.x())/before.width();y=(point.y()-before.y())/before.height()
            self.zoom=max(1.,min(5.,self.zoom*(1.25 if e.angleDelta().y()>0 else .8)))
            after=self.target();self.offset+=point-QPoint(round(after.x()+x*after.width()),round(after.y()+y*after.height()))
            if self.zoom==1.:self.offset=QPoint()
            self.start=self.end=self.box=None;self.confirm.setEnabled(False);self.update()
        def mousePressEvent(self,e):
            if e.button()==Qt.MouseButton.LeftButton and e.position().y()>55 and self.target().contains(e.position().toPoint()):
                self.start=e.position().toPoint();self.end=self.start;self.dragging=True;self.box=None;self.confirm.setEnabled(False);self.update()
        def mouseMoveEvent(self,e):
            if self.dragging:self.end=e.position().toPoint();self.update()
        def mouseReleaseEvent(self,e):
            if not self.dragging:return
            self.dragging=False;self.end=e.position().toPoint();t=self.target()
            r=QRect(self.start,self.end).normalized().intersected(t).intersected(QRect(0,55,self.width(),self.height()-55))
            if r.width()<4 or r.height()<4:self.start=None;self.update();return
            self.start=r.topLeft();self.end=r.bottomRight()
            self.box=(max(0,int((r.left()-t.left())*self.image.width/t.width())),max(0,int((r.top()-t.top())*self.image.height/t.height())),
                      min(self.image.width,round((r.right()+1-t.left())*self.image.width/t.width())),min(self.image.height,round((r.bottom()+1-t.top())*self.image.height/t.height())))
            self.confirm.setEnabled(self.box[2]>self.box[0] and self.box[3]>self.box[1]);self.update()
            self.help.setText(tr("Região selecionada: ")+f"{self.box[2]-self.box[0]} × {self.box[3]-self.box[1]} px")
        def confirm_box(self):
            if self.confirm.isEnabled():self.accept()
        def keyPressEvent(self,e):
            if e.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter):self.confirm_box()
            elif self.zoom>1 and e.key() in (Qt.Key.Key_Left,Qt.Key.Key_Right,Qt.Key.Key_Up,Qt.Key.Key_Down):
                delta={Qt.Key.Key_Left:QPoint(40,0),Qt.Key.Key_Right:QPoint(-40,0),Qt.Key.Key_Up:QPoint(0,40),Qt.Key.Key_Down:QPoint(0,-40)}[e.key()]
                self.offset+=delta;self.start=self.end=self.box=None;self.confirm.setEnabled(False);self.update()
            else:super().keyPressEvent(e)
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
        b=QPushButton(tr(text));b.setAccessibleName(tr(text));b.clicked.connect(lambda checked=False:fn())
        if accent:b.setObjectName("primary")
        return b
    class Bar(QWidget):
        def __init__(self,owner):
            super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.WindowStaysOnTopHint)
            self.owner=owner;self.setWindowTitle("Evidence · coleta ativa");self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            box=QVBoxLayout(self);self.status=QLabel("●  Sessão em andamento");self.status.setObjectName("live");box.addWidget(self.status)
            row=QHBoxLayout();self.print=button("Tela",lambda:owner.capture(False));self.region=button("Região",lambda:owner.capture(True))
            for b in (self.print,self.region,button("Web",owner.web_dialog),button("Observação",owner.note),button("Ocultar",owner.toggle),button("Encerrar",owner.end,True)):row.addWidget(b)
            box.addLayout(row);self.keys=QLabel("Ctrl+Shift+F9 Tela  ·  F10 Região  ·  F11 Barra  ·  F7 Nota  ·  F8 Encerrar");self.keys.setWordWrap(True);box.addWidget(self.keys)
        def closeEvent(self,e):e.ignore();self.owner.hide_controls()
    class Window(QWidget):
        def __init__(self):
            super().__init__();self.setWindowTitle("Evidence "+VERSION);self.resize(880,700);self.s=None;self.rec=None;self.busy=False;self.web_active=False;self.anchors=None
            self.hot=Hotkeys(self);QApplication.instance().installNativeEventFilter(self.hot);self.bar=Bar(self)
            self.timer=QTimer(self);self.timer.timeout.connect(self.tick)
            self.setMinimumSize(580,480)
            l=QVBoxLayout(self);l.setContentsMargins(20,16,20,16);l.setSpacing(10)
            header=QHBoxLayout();head=QLabel("Evidence");head.setObjectName("heading");header.addWidget(head)
            header.addStretch();version=QLabel(VERSION+" · "+tr("Candidata"));version.setObjectName("muted");header.addWidget(version);l.addLayout(header)
            nav=QHBoxLayout();self.nav=QButtonGroup(self);self.nav.setExclusive(True)
            self.pages=QStackedWidget()
            for i,label in enumerate(("Início","Sessões","Verificar","Ajustes")):
                b=button(label,lambda n=i:self.navigate(n));b.setCheckable(True);self.nav.addButton(b,i);nav.addWidget(b)
            self.nav.button(0).setChecked(True);l.addLayout(nav);l.addWidget(self.pages,1)
            home=QWidget();hl=QVBoxLayout(home);hl.setContentsMargins(0,0,0,0)
            scroll=QScrollArea();scroll.setWidgetResizable(True);hl.addWidget(scroll,1)
            content=QWidget();scroll.setWidget(content);body=QVBoxLayout(content);body.setContentsMargins(4,4,8,4)
            def section(text):
                x=QLabel(tr(text));x.setObjectName("section");body.addWidget(x)
            section("Nova coleta")
            intro=QLabel(tr("Escolha como documentar o fato, indique a pasta do caso e inicie. Os arquivos originais serão preservados."));intro.setWordWrap(True);intro.setObjectName("muted");body.addWidget(intro)
            self.form=QWidget();form=QVBoxLayout(self.form);form.setContentsMargins(0,0,0,0);body.addWidget(self.form)
            self.mode=QComboBox()
            modes=[("Capturas de tela","prints","Imagens avulsas"),("Gravação contínua (sem áudio)","video","Vídeo MP4"),("Sessão híbrida (sem áudio)","hibrido","Vídeo e imagens"),("Páginas web (FreeTSA / arquivos web)","web","URL pública ou arquivo web")]
            self.modecards=QButtonGroup(self);self.modecards.setExclusive(True)
            for i in range(0,4,2):
                row=QHBoxLayout()
                for j,(title,value,sub) in enumerate(modes[i:i+2],i):
                    self.mode.addItem(tr(title),value)
                    b=button(title,lambda k=j:self.mode.setCurrentIndex(k));b.setText(tr(title)+"\n"+tr(sub));b.setToolTip(tr(sub));b.setCheckable(True);self.modecards.addButton(b,j);row.addWidget(b,1)
                form.addLayout(row)
            self.modecards.button(0).setChecked(True)
            self.operator=QLineEdit(prefs.get("operator",""));self.case=QLineEdit();self.desc=QPlainTextEdit();self.desc.setPlaceholderText(tr("O que será documentado?"));self.desc.setMaximumHeight(72)
            self.dest=QLineEdit(prefs.get("dest",str(Path.home())));dr=QHBoxLayout();dr.addWidget(self.dest);dr.addWidget(button("Escolher…",self.choose))
            f=QFormLayout();f.setVerticalSpacing(8)
            for name,field in (("Responsável",self.operator),("Caso / processo",self.case),("Finalidade",self.desc)):
                label=QLabel(tr(name));label.setBuddy(field);field.setAccessibleName(tr(name));f.addRow(label,field)
            self.dest.setAccessibleName(tr("Pasta do caso"));f.addRow(tr("Pasta do caso"),dr);form.addLayout(f)
            self.context=QCheckBox(tr("Preservar também a tela integral ao capturar região"));self.context.setChecked(prefs.get("context",False))
            self.mp4=QLabel(tr("MP4 gerado automaticamente ao encerrar (sem áudio)"));self.mp4.setWordWrap(True)
            self.tsa=QCheckBox(tr("Certificação temporal FreeTSA (internet)"));self.tsa.setChecked(prefs.get("freetsa",True))
            self.ots=QCheckBox(tr("Bitcoin / OpenTimestamps (opcional; pode demorar)"));self.ots.setChecked(prefs.get("bitcoin_optional",False))
            self.ntp=QCheckBox(tr("Consultar referências públicas de horário NTP"));self.ntp.setChecked(prefs.get("ntp",True))
            self.sign=QCheckBox(tr("Assinar PDF ao encerrar (FreeTSA; solicitar certificado)"));self.sign.setChecked(prefs.get("sign",True))
            self.profile=QComboBox()
            for t in ("Recomendado · FreeTSA e assinatura","Local · sem consultas externas","Personalizado"):self.profile.addItem(tr(t))
            form.addWidget(QLabel(tr("Perfil de certificação")));form.addWidget(self.profile)
            self.advanced=QWidget();adv=QVBoxLayout(self.advanced);adv.setContentsMargins(5,0,0,0)
            self.frames=QCheckBox("Conferir cada quadro do MP4 ao finalizar ou recuperar (mais lento)")
            for widget in (self.tsa,self.sign,self.ntp,self.ots,self.context,self.mp4,self.frames):adv.addWidget(widget)
            self.advancedbtn=button("Opções avançadas",lambda:self.advanced.setVisible(self.advancedbtn.isChecked()));self.advancedbtn.setCheckable(True);form.addWidget(self.advancedbtn);form.addWidget(self.advanced)
            self.advanced.hide()
            self.profile.currentIndexChanged.connect(self.select_profile)
            for cb in (self.tsa,self.sign,self.ntp,self.ots):cb.toggled.connect(self.sync_profile)
            self.sync_profile()
            if self.profile.currentIndex()==2:self.advancedbtn.setChecked(True);self.advanced.show()
            self.mode.currentIndexChanged.connect(lambda i:(self.modecards.button(i).setChecked(True),self.options()))
            self.options()
            warn=QLabel(tr("A captura de tela inclui todos os monitores. A certificação temporal envia hashes; captura web remota envia a URL pública."));warn.setWordWrap(True);warn.setObjectName("warning");body.addWidget(warn);body.addStretch()
            self.status=QLabel(tr("Pronto para iniciar."));self.status.setWordWrap(True);hl.addWidget(self.status)
            self.startbtn=button("Iniciar sessão de coleta",self.start,True);hl.addWidget(self.startbtn)
            self.restorebtn=button("Restaurar controles da coleta",self.restore_controls,True);hl.addWidget(self.restorebtn);self.restorebtn.hide()
            self.pages.addWidget(home)
            self.sessionspage=QWidget();self.sessionlayout=QVBoxLayout(self.sessionspage);self.pages.addWidget(self.sessionspage)
            from verifier_gui import dialog
            self.verifier=dialog(self,embedded=True);self.pages.addWidget(self.verifier)
            settings=QWidget();sl=QVBoxLayout(settings)
            title=QLabel(tr("Preferências e ferramentas"));title.setObjectName("section");sl.addWidget(title)
            self.themeselect=QComboBox()
            for label,value in (("Sistema","system"),("Claro","light"),("Escuro","dark")):self.themeselect.addItem(tr(label),value)
            self.themeselect.setCurrentIndex(max(0,self.themeselect.findData(prefs.get("theme","system"))));self.themeselect.currentIndexChanged.connect(self.set_theme)
            sl.addWidget(QLabel(tr("Aparência")));sl.addWidget(self.themeselect)
            self.recoverbtn=button("Recuperar sessão interrompida",self.recover)
            self.verifybtn=button("Verificar pasta / ZIP",self.verify_dialog)
            self.sealbtn=button("Central de sessões",lambda:self.navigate(1))
            self.oldseal=button("Selagem avulsa / anterior",self.seal_dialog)
            self.updatebtn=button("Verificar atualizações",self.check_updates)
            for b in (self.recoverbtn,self.oldseal,self.updatebtn,button("Diagnóstico / dependências",self.diagnostics)):sl.addWidget(b)
            self.history=QListWidget();self.history.setAccessibleName(tr("Eventos da última sessão"));sl.addWidget(QLabel(tr("Eventos da última sessão")));sl.addWidget(self.history,1)
            self.pages.addWidget(settings)
            self.tray=None
            if QSystemTrayIcon.isSystemTrayAvailable():
                self.tray=QSystemTrayIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon),self)
                menu=QMenu(self);menu.addAction(tr("Restaurar controles da coleta"),self.restore_controls);menu.addAction(tr("Encerrar"),lambda:self.end())
                self.tray.setContextMenu(menu);self.tray.activated.connect(lambda reason:self.restore_controls() if self.s and reason==QSystemTrayIcon.ActivationReason.Trigger else None)
            apply(self);apply(self.bar)
            self.update_active=False
            if not smoke:QTimer.singleShot(1500,lambda:self.check_updates(automatic=True))
        def navigate(self,index):
            if self.s:return
            if index==1:
                while self.sessionlayout.count():
                    item=self.sessionlayout.takeAt(0)
                    if item.widget():
                        item.widget().hide();item.widget().setParent(None);item.widget().deleteLater()
                self.sessionlayout.addWidget(self.central(embedded=True))
            self.nav.button(index).setChecked(True);self.pages.setCurrentIndex(index)
        def select_profile(self,index):
            if index==2:
                self.advancedbtn.setChecked(True);self.advanced.show();return
            for cb,val in zip((self.tsa,self.sign,self.ntp,self.ots),(index==0,index==0,index==0,False)):
                prev=cb.blockSignals(True);cb.setChecked(val);cb.blockSignals(prev)
        def sync_profile(self,*_):
            vals=tuple(c.isChecked() for c in (self.tsa,self.sign,self.ntp,self.ots))
            idx=0 if vals==(True,True,True,False) else 1 if not any(vals) else 2
            old=self.profile.blockSignals(True);self.profile.setCurrentIndex(idx);self.profile.blockSignals(old)
        def set_theme(self,*_):
            value=self.themeselect.currentData()
            prefs["theme"]=value
            try:
                current=json.loads(config.read_text(encoding="utf-8"))
            except Exception:current={}
            current["theme"]=value;atomic(config,json.dumps(current,ensure_ascii=False).encode())
            theme(QApplication.instance(),value)
        def restore_controls(self):
            if not self.s or self.busy:return
            self.hide();self.bar.show();self.bar.raise_()
        def hide_controls(self):
            if not self.s or self.busy:return
            self.bar.hide()
            if self.tray is None:
                self.show();self.raise_();self.restorebtn.show()
                self.status.setText(tr("Coleta ativa. Restaure os controles para continuar."))
        def set_active(self,active):
            for b in self.nav.buttons():b.setEnabled(not active)
            self.restorebtn.setVisible(active)
            if self.tray:self.tray.setVisible(active)
        def diagnostics(self):
            from diagnostics import check
            state=check();dlg=QDialog(self);dlg.resize(750,440);dlg.setWindowTitle("Evidence — Diagnóstico")
            l=QVBoxLayout(dlg);details=QPlainTextEdit(json.dumps(state,ensure_ascii=False,indent=2));details.setReadOnly(True);l.addWidget(details)
            l.addWidget(button("Fechar",dlg.accept));dlg.exec()
        def check_updates(self,automatic=False):
            if self.s or self.update_active or (automatic and (QApplication.activeModalWidget() or self.pages.currentIndex()!=0)):return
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
                if self.s or (automatic and (QApplication.activeModalWidget() or self.pages.currentIndex()!=0)):return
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
            self.bar.print.setEnabled(self.mode.currentData() in ("prints","hibrido"));self.bar.region.setEnabled(self.mode.currentData() in ("prints","hibrido"))
        def error(self,e):QMessageBox.critical(self,"Evidence",str(e))
        def choose(self):
            p=QFileDialog.getExistingDirectory(self,"Pasta do caso",self.dest.text())
            if p:self.dest.setText(p)
        def start(self):
            if self.s or self.update_active:return
            mode=self.mode.currentData()
            try:
                raw=self.dest.text().strip()
                dest=Path(raw)
                if not raw or not dest.is_absolute() or not dest.is_dir():raise ValueError("Selecione uma pasta de destino existente (caminho absoluto).")
                rect=bounds() if mode!="web" else None
                if requires_mp4(mode):locate()
                if not self.operator.text().strip():raise ValueError("Informe o responsável.")
                if QMessageBox.question(self,"Confirmar coleta","Iniciar sessão de páginas web? Nenhuma URL será enviada sem confirmação." if mode=="web" else "A sessão pode captar informações de todos os monitores. Iniciar agora?")!=QMessageBox.StandardButton.Yes:return
                if mode!="web":self.hot.register()
                atomic(config,json.dumps({**prefs,"theme":self.themeselect.currentData(),"language":"pt","operator":self.operator.text(),"dest":str(dest),"context":self.context.isChecked(),"freetsa":self.tsa.isChecked(),"bitcoin_optional":self.ots.isChecked(),"ntp":self.ntp.isChecked(),"sign":self.sign.isChecked()},ensure_ascii=False).encode())
                self.s=Session.create(dest,mode,self.case.text(),self.operator.text(),self.desc.toPlainText(),rect,organized=True)
                self.s.compare_frames=self.frames.isChecked()
                remember(self.s.root);self.set_active(True)
                if self.tsa.isChecked() or self.ots.isChecked() or self.ntp.isChecked():
                    self.anchors=temporal.Anchors(self.s.root,self.ots.isChecked(),self.ntp.isChecked(),dual=self.tsa.isChecked());self.anchors.mark(self.s,"inicio")
                self.rec=Recorder(self.s,rect) if requires_mp4(mode) else None
                self.history.clear();self.form.setEnabled(False);self.startbtn.setEnabled(False);self.recoverbtn.setEnabled(False);self.verifybtn.setEnabled(False);self.sealbtn.setEnabled(False);self.oldseal.setEnabled(False);self.updatebtn.setEnabled(False)
                self.bar.print.setEnabled(mode in ("prints","hibrido"));self.bar.region.setEnabled(mode in ("prints","hibrido"))
                self.bar.keys.setVisible(mode!="web");self.bar.resize(550,105);self.bar.move(QApplication.primaryScreen().availableGeometry().topLeft()+QPoint(15,15))
                self.hide();self.bar.show()
                self.busy=True
                QTimer.singleShot(450,self.start_recording)
            except Exception as e:
                if self.s:
                    try:self.s.event("falha_gravacao",motivo=str(e));self.s.close()
                    finally:self.s=None
                if self.anchors:self.anchors.close();self.anchors=None
                self.hot.close();self.set_active(False);self.form.setEnabled(True);self.startbtn.setEnabled(True);self.show();self.error(e)
        def start_recording(self):
            try:
                if self.rec:self.rec.start()
                self.timer.start(1000);self.busy=False;self.tick()
                if self.mode.currentData()=="web":self.web_dialog()
            except Exception as e:
                self.busy=False;self.s.event("falha_gravacao",motivo=str(e));self.error(e);self.end(confirm=False)
        def tick(self):
            if not self.s or self.busy:return
            try:
                if self.rec and not self.rec.closed:
                    if self.rec.proc.poll() is not None:
                        self.rec.stop(False)
                        self.busy=True
                        self.bar.hide()
                        try:
                            box=QMessageBox(QMessageBox.Icon.Warning,"Gravação interrompida",
                                "O vídeo parou. Os segmentos disponíveis serão conferidos ao finalizar. Encerrar agora para poder iniciar outra sessão? Se escolher Não, a sessão continuará sem vídeo.",
                                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
                            box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
                            box.setDefaultButton(QMessageBox.StandardButton.No)
                            finish=box.exec()==QMessageBox.StandardButton.Yes
                        finally:
                            self.busy=False
                            self.bar.show()
                        if finish:
                            self.end(confirm=False)
                            return
                    else:self.rec.collect()
                if self.anchors:self.anchors.tick(self.s)
                es=self.s.events;elapsed=int((time.monotonic_ns()-self.s.start_ns)/1e9)
                count=len(captures(es))
                recording=(" · vídeo ativo (processo)" if not self.rec.closed else " · vídeo encerrado / verifique ocorrências") if self.rec else ""
                free=shutil.disk_usage(self.s.root).free/(1024**3)
                self.bar.status.setText(f"●  {elapsed//60:02d}:{elapsed%60:02d}  ·  {count} captura(s)"+recording+f"  ·  {free:.1f} GB livres")
            except Exception as e:
                self.timer.stop()
                try:self.s.event("falha_gravacao",motivo=str(e))
                except Exception:pass
                self.error(e);
                if self.web_active:
                    current=QApplication.activeModalWidget()
                    if current:current.reject()
                else:self.end(confirm=False)
        def toggle(self):
            if not self.s or self.busy:return
            self.hide_controls() if self.bar.isVisible() else self.restore_controls()
        def capture(self,region):
            if not self.s or self.busy or self.mode.currentData() not in ("prints","hibrido"):return
            self.busy=True;was=self.bar.isVisible();self.bar.hide();self.hide()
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
                    if not d.exec():self.s.event("captura_cancelada",motivo="Seleção cancelada pelo operador");return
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
                elif self.tray is None:self.show()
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
            info=QLabel("");info.setTextFormat(Qt.TextFormat.PlainText);info.setWordWrap(True);layout.addWidget(info)
            def perform():
                try:
                    address=url.text().strip();web.validate_request(self.s,address,"remota")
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
                except Exception as e:info.setText(web.web_error(e))
                finally:self.busy=False
            def local_page():
                try:
                    address=url.text().strip();web.validate_request(self.s,address,"local")
                    if QMessageBox.question(dlg,"Captura integral local","Abrir a URL pública em perfil de navegador temporário e isolado (sem login)?")!=QMessageBox.StandardButton.Yes:return
                    self.busy=True
                    capture=self.run_job(dlg,lambda:web.collect_full_page(self.s,address))
                    if self.anchors and (self.tsa.isChecked() or self.ots.isChecked()):self.anchors.mark_capture(self.s)
                    data=capture["dados"]
                    msg=data.get("aviso_http") or f"HTTP {data['status_http']} · Imagem e metadados preservados. Confira o conteúdo e as imagens carregadas."
                    if data["url_final"]!=address:msg+="\nURL final: "+data["url_final"]
                    info.setTextFormat(Qt.TextFormat.PlainText)
                    info.setText(msg)
                    if data.get("aviso_http"):
                        box=QMessageBox(dlg)
                        box.setWindowTitle("Atenção à resposta do site")
                        box.setTextFormat(Qt.TextFormat.PlainText)
                        box.setText(msg+"\nA imagem foi preservada. Uma nova tentativa cria outro registro.")
                        view=box.addButton("Ver imagem",QMessageBox.ButtonRole.ActionRole)
                        retry=box.addButton("Capturar novamente",QMessageBox.ButtonRole.ActionRole)
                        box.addButton("Manter",QMessageBox.ButtonRole.RejectRole)
                        box.exec()
                        if box.clickedButton()==view:open_local(self.s.root/data["arquivo"])
                        elif box.clickedButton()==retry:QTimer.singleShot(0,local_page)
                except Exception as e:info.setText(web.web_error(e))
                finally:self.busy=False
            def import_web():
                paths=QFileDialog.getOpenFileNames(dlg,"Importar arquivos preservados por SingleFile / Webrecorder","","Arquivos web (*.html *.htm *.wacz)")[0]
                if not paths:return
                self.busy=True
                try:
                    self.run_job(dlg,lambda:[web.import_archive(self.s,p) for p in paths])
                    info.setText(f"{len(paths)} arquivo(s) importado(s), sem execução do conteúdo. Pastas de recursos não são incluídas. Para preservar recursos, use HTML autossuficiente ou WACZ.")
                except Exception as e:info.setText(web.web_error(e))
                finally:self.busy=False
            layout.addWidget(button("Capturar URL remota (FreeTSA)",perform,True));layout.addWidget(button("Capturar página integral (navegador local)",local_page));layout.addWidget(button("Importar HTML / WACZ",import_web));layout.addWidget(button("Voltar à sessão",dlg.accept))
            # Prevent global hotkeys and session finalization while this dialog is open.
            apply(dlg);self.web_active=True
            try:dlg.exec()
            finally:self.web_active=False;self.busy=False;self.tick()
        def note(self):
            if not self.s or self.busy:return
            self.busy=True;was=self.bar.isVisible();self.bar.hide();self.hide()
            try:
                dlg=QDialog(None,Qt.WindowType.Dialog|Qt.WindowType.WindowStaysOnTopHint)
                dlg.setWindowTitle("Evidence · Registrar observação")
                dlg.setWindowModality(Qt.WindowModality.ApplicationModal);dlg.resize(580,350)
                layout=QVBoxLayout(dlg);title=QLabel("Observação do operador");title.setStyleSheet("font-size:20pt;font-weight:700");layout.addWidget(title)
                layout.addWidget(QLabel("O texto será registrado na cadeia de eventos."))
                field=QPlainTextEdit();field.setPlaceholderText("Descreva o fato observado…");layout.addWidget(field,1)
                assoc=QComboBox();last=captures(self.s.events)
                for i,event in reversed(list(enumerate(last,1))):assoc.addItem(f"Captura {i:02d} · "+br(acquisition(event)),event["seq"])
                if self.mode.currentData() in ("prints","hibrido"):assoc.addItem("Próxima captura","proxima")
                assoc.addItem("Sessão em geral","sessao")
                if not last:assoc.setCurrentIndex(assoc.count()-1)
                layout.addWidget(QLabel(tr("Vincular à:")));layout.addWidget(assoc)
                thumb=QLabel();thumb.setAlignment(Qt.AlignmentFlag.AlignCenter);layout.addWidget(thumb)
                def note_preview(*_):
                    target=next((ev for ev in last if ev["seq"]==assoc.currentData()),None)
                    thumb.setVisible(target is not None)
                    if target:
                        pix=QPixmap(str(self.s.root/target["dados"]["arquivo"]))
                        thumb.setPixmap(pix.scaled(250,110,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
                assoc.currentIndexChanged.connect(note_preview);note_preview()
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
                    self.s.event("observacao",texto=field.toPlainText().strip(),vinculo="ultima" if isinstance(scope,int) else scope,captura_seq=scope if isinstance(scope,int) else None)
            except Exception as e:self.error(e)
            finally:
                self.busy=False
                if was:self.bar.show()
                elif self.tray is None:self.show()
                self.tick()
        def review(self,s):
            es=captures(s.events)
            if not es:return []
            dlg=QDialog(self);dlg.setWindowTitle("Selecionar registros para o relatório");dlg.resize(720,530)
            layout=QVBoxLayout(dlg);label=QLabel("Selecione as imagens que deseja destacar no PDF e HTML. Todas as capturas originais, inclusive as não selecionadas, permanecerão no dossiê e no ZIP.")
            label.setWordWrap(True);layout.addWidget(label)
            li=QListWidget();li.setIconSize(__import__("PySide6.QtCore",fromlist=["QSize"]).QSize(125,80))
            preview=QLabel(tr("Selecione uma captura para visualizar"));preview.setAlignment(Qt.AlignmentFlag.AlignCenter);preview.setMinimumWidth(240);preview.setWordWrap(True)
            pane=QHBoxLayout();pane.addWidget(li,1);pane.addWidget(preview,1);layout.addLayout(pane)
            def update_preview(item,*_):
                if not item:preview.clear();return
                event=next((ev for ev in es if ev["seq"]==item.data(Qt.ItemDataRole.UserRole)),None)
                if event:
                    pix=QPixmap(str(s.root/event["dados"]["arquivo"]))
                    preview.setPixmap(pix.scaled(max(220,preview.width()-8),360,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            li.currentItemChanged.connect(update_preview)
            for i,e in enumerate(es,1):
                d=e["dados"]; item=QListWidgetItem(f"Captura {i:02d} · "+("Região" if d.get("regiao_px") else "Tela integral")+" · "+br(acquisition(e)))
                item.setData(Qt.ItemDataRole.UserRole,e["seq"]);item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked);item.setIcon(QIcon(str(s.root/d["arquivo"])));li.addItem(item)
            li.setCurrentRow(0)
            count=QLabel();layout.addWidget(count)
            def refresh_count(*_):count.setText(f"{sum(li.item(i).checkState()==Qt.CheckState.Checked for i in range(li.count()))} / {li.count()} "+tr("selecionadas"))
            li.itemChanged.connect(refresh_count);refresh_count()
            row=QHBoxLayout()
            def select_all(value):
                for i in range(li.count()):li.item(i).setCheckState(Qt.CheckState.Checked if value else Qt.CheckState.Unchecked)
            row.addWidget(button("Selecionar todas",lambda:select_all(True)));row.addWidget(button("Desmarcar todas",lambda:select_all(False)));layout.addLayout(row)
            buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
            buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Gerar relatório")
            buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Incluir todas")
            buttons.accepted.connect(dlg.accept);buttons.rejected.connect(dlg.reject);layout.addWidget(buttons)
            if not dlg.exec():return [e["seq"] for e in es]
            return [li.item(i).data(Qt.ItemDataRole.UserRole) for i in range(li.count()) if li.item(i).checkState()==Qt.CheckState.Checked]
        def run_job(self,parent,fn,label="Conferindo registros; aguarde…"):
            progress=QProgressDialog(tr(label),"",0,0,parent)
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
        def end(self,confirm=True):
            if not self.s or self.busy or self.web_active:return
            # QMessageBox runs a nested event loop: reserve the session before
            # showing it, so native hotkeys cannot start a competing operation.
            self.busy=True
            confirmed=False;bar_visible=self.bar.isVisible()
            try:
                if not confirm:confirmed=True
                else:
                    self.bar.hide()
                    box=QMessageBox(QMessageBox.Icon.Question,tr("Encerrar sessão"),tr("Encerrar a coleta e preparar os arquivos?"),QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
                    box.setWindowModality(Qt.WindowModality.ApplicationModal);box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
                    box.setDefaultButton(QMessageBox.StandardButton.No);box.setEscapeButton(QMessageBox.StandardButton.No)
                    box.show();box.raise_();box.activateWindow()
                    confirmed=box.exec()==QMessageBox.StandardButton.Yes
            finally:
                if not confirmed:
                    self.busy=False
                    if bar_visible:self.bar.show();self.bar.raise_()
            if not confirmed:return
            self.timer.stop();self.bar.hide();self.hot.close();self.show();self.status.setText("Finalizando mídias e relatórios…");QApplication.processEvents()
            s=self.s
            try:
                if self.rec and self.rec.proc and not self.rec.closed:self.rec.stop()
                s.event("fim_coleta")
                if self.anchors:self.anchors.mark(s,"fim")
                video_result=self.run_job(self,lambda:finalize_video(s),"Consolidando vídeo MP4…") if requires_mp4(s.events[0]["dados"]["modo"]) else {"estado":"nao_aplicavel"}
                s.event("selecao_relatorio",capturas_seq=self.review(s))
                for n in __import__("core").entries(s.root):
                    if n not in s.registered() and n not in (".lock","Eventos.jsonl"):s.register(n,"artefato_recuperado",observacao="Arquivo sem evento anterior")
                s.event("selagem_planejada",assinatura=self.sign.isChecked(),ots=self.ots.isChecked(),ntp=self.ntp.isChecked(),rfc3161=self.tsa.isChecked())
                s.event("encerramento")
                extra="";seal=None;signed_emission=False
                if video_result["estado"]=="falha":
                    extra+="\nATENÇÃO: MP4 não gerado. Segmentos originais preservados na auditoria. Motivo: "+video_result["motivo"]
                elif video_result["estado"]=="parcial":
                    extra+="\nAtenção: "+video_result["motivo"]
                elif video_result["estado"]=="gerado":
                    extra+="\nVídeo MP4 consolidado e preservado."
                if self.anchors:
                    try:self.run_job(self,self.anchors.close,"Consultando referências temporais…")
                    except Exception as e:extra+="\nConsulta temporal incompleta: "+str(e)
                    finally:self.anchors=None
                status,z=self.run_job(self,lambda:(publish(s),export_zip(s.root)),"Gerando relatório e pacote de evidências…")
                organized.present(s.root,seal)
                remember(s.root)
                try:
                    self.status.setText("Coleta preservada. Preparando certificação e emissão…");QApplication.processEvents()
                    result=finalizacao.after_collection(s.root,self.tsa.isChecked(),self.ots.isChecked(),self.sign.isChecked(),assinatura.choose,lambda fn:self.run_job(self,fn))
                    if result["estado"]=="emitido":
                        signed_emission=True;extra+="\nPDF assinado e ZIP emitidos: "+str(result["pdf"])
                    elif result["estado"]=="adiado":extra+="\nAssinatura adiada. Emita posteriormente na Central de sessões."
                    elif self.tsa.isChecked() or self.ots.isChecked():extra+="\nColeta preservada. Se estiver offline, reconecte-se e atualize a certificação na Central antes de emitir o PDF assinado."
                    elif self.sign.isChecked():extra+="\nSem ancoragem externa solicitada; assinatura avulsa disponível."
                except Exception as e:extra+="\nColeta preservada. Emissão pendente. Confira a conexão, atualize a certificação e tente novamente na Central: "+str(e)
                folder=organized.outer(s.root) or s.root
                self.status.setText(status+"\n"+str(folder)+extra)
                resultdlg=QDialog(self);resultdlg.setWindowTitle(tr("Sessão preservada"));rl=QVBoxLayout(resultdlg);info=QLabel(str(folder)+"\n"+extra);info.setTextFormat(Qt.TextFormat.PlainText);info.setWordWrap(True);rl.addWidget(info);rl.addWidget(button("Abrir pasta",lambda:open_local(folder)))
                for artifact in sorted(folder.glob("*.pdf"))+sorted(folder.glob("Evidencias*.zip")):
                    rl.addWidget(button(artifact.name,lambda p=artifact:open_local(p)))
                if not signed_emission and z.is_file():rl.addWidget(button("Abrir ZIP da coleta (local)",lambda:open_local(z)))
                if video_result["estado"] in ("gerado","parcial"):
                    mp4=s.root/video_result["arquivo"]
                    if mp4.is_file():rl.addWidget(button("Abrir MP4 (auditoria)",lambda:open_local(mp4)))
                rl.addWidget(button("Fechar",resultdlg.accept));resultdlg.exec()
            except Exception as e:
                self.status.setText("Sessão não publicada integralmente. Use Recuperar ou Verificar: "+str(s.root));self.error(e)
            finally:
                if self.rec and self.rec.proc and self.rec.proc.poll() is None:
                    self.rec.proc.kill();self.rec.proc.wait()
                if self.anchors:
                    try:self.anchors.close()
                    except Exception:pass
                    self.anchors=None
                s.close();self.s=None;self.rec=None;self.busy=False;self.set_active(False)
                self.form.setEnabled(True);self.startbtn.setEnabled(True);self.recoverbtn.setEnabled(True);self.verifybtn.setEnabled(True);self.sealbtn.setEnabled(True);self.oldseal.setEnabled(True);self.updatebtn.setEnabled(True)
                for ev in s.events:self.history.addItem(f'{ev["local"][11:23]}  ·  {ev["tipo"]}')
        def recover(self,path=None):
            path=path or QFileDialog.getExistingDirectory(self,"Selecione pasta EV-… interrompida",self.dest.text())
            if not path:return
            s=None
            try:
                frames=self.frames.isChecked()
                s=self.run_job(self,lambda:Session.recover(organized.original(path),compare_frames=frames),"Recuperando arquivos e conferindo segmentos de vídeo…")
                status=publish(s);export_zip(s.root);organized.present(s.root);remember(s.root)
                notes=[e["dados"].get("observacao") or e["dados"].get("motivo","") for e in s.events if e["tipo"] in ("video_parcial","falha_mp4")]
                self.status.setText("\n".join([status,*notes,str(organized.outer(s.root) or s.root)]))
            except Exception as e:self.error(e)
            finally:
                if s:s.close()
        def central(self,embedded=False):
            dlg=QWidget(self) if embedded else QDialog(self);dlg.setWindowTitle("Central de sessões — Evidence");dlg.resize(900,600)
            outer=QVBoxLayout(dlg);scroll=QScrollArea();scroll.setWidgetResizable(True);outer.addWidget(scroll)
            content=QWidget();scroll.setWidget(content);layout=QVBoxLayout(content);layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
            label=QLabel("Selecione uma sessão. FreeTSA permite emissão assinada sem Bitcoin. A blockchain é opcional.");label.setWordWrap(True);layout.addWidget(label)
            search=QLineEdit();search.setPlaceholderText(tr("Buscar sessão, caso ou pasta…"));layout.addWidget(search)
            statefilter=QComboBox();statefilter.addItems([tr(x) for x in ("Todas as sessões","Encerradas","Interrompidas")]);layout.addWidget(statefilter)
            li=QListWidget();li.setMinimumHeight(120);layout.addWidget(li,1)
            details=QPlainTextEdit();details.setReadOnly(True);details.setMinimumHeight(100);details.setMaximumHeight(200);layout.addWidget(details)
            def fill():
                current=li.currentItem();prior=current.data(Qt.ItemDataRole.UserRole) if current else None
                li.clear()
                for r in reversed(known()):
                    if not r.is_dir():continue
                    try:
                        ev,_=__import__("core").parse_log((r/"Eventos.jsonl").read_bytes())
                        state=finalizacao.status(r) if ev[-1]["tipo"] in ("encerramento","encerramento_recuperado") else "Sessão interrompida · recuperar"
                        acquired,emissions=finalizacao.session_versions(r)
                        versions=", ".join(sorted({e.get("versao_emissao","Anterior à 2.4.1 (não registrada)") for e in emissions})) or "Ainda não emitido"
                        state+=f"\nAquisição {acquired} | Emissão {versions}"
                    except Exception as e:state="Erro: "+str(e)
                    try:
                        ev,_=__import__("core").parse_log((r/"Eventos.jsonl").read_bytes());case=ev[0]["dados"].get("caso","")
                    except Exception:case=""
                    desc=(case+" · " if case else "")+r.name+" · "+state+"\n"+str(organized.outer(r) or r)
                    if search.text().casefold() not in desc.casefold():continue
                    interrupted=state.startswith("Sessão interrompida")
                    if statefilter.currentIndex()==1 and interrupted or statefilter.currentIndex()==2 and not interrupted:continue
                    item=QListWidgetItem(desc);item.setData(Qt.ItemDataRole.UserRole,str(r));li.addItem(item)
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
                        res=run_job(lambda:finalizacao.verify_final(r,path,network));__import__("verifier_gui").result_dialog(dlg,res)
                except Exception as e:self.error(e)
            row=QGridLayout()
            addbtn=button("Adicionar dossiê",add);refreshbtn=button("Atualizar FreeTSA",lambda:update(False));emitbtn=button("Emitir PDF (FreeTSA)",lambda:emit("imediato"),True);checkbtn=button("Verificar PDF",check)
            for i,b in enumerate((addbtn,refreshbtn,emitbtn,checkbtn)):row.addWidget(b,i//2,i%2)
            layout.addLayout(row)
            layout.addWidget(QLabel("Bitcoin (opcional)"));optional=QHBoxLayout();btcbtn=button("Consultar Bitcoin",lambda:update(True));compbtn=button("Complementar Bitcoin",lambda:emit("bitcoin"));optional.addWidget(btcbtn);optional.addWidget(compbtn);layout.addLayout(optional)
            search.textChanged.connect(lambda _:fill())
            actions=QHBoxLayout()
            folderbtn=button("Abrir pasta",lambda:open_local(organized.outer(selected()) or selected()) if li.currentItem() else None);actions.addWidget(folderbtn)
            def recover_selected():
                if li.currentItem():
                    r=selected()
                    if QMessageBox.question(dlg,"Recuperação","Recuperar a sessão selecionada?")==QMessageBox.StandardButton.Yes:self.recover(str(r));fill()
            recoverbtn=button("Recuperar selecionada",recover_selected);actions.addWidget(recoverbtn);layout.addLayout(actions)
            def selection_changed(*_):
                closed=False;valid=False;ready=False
                if li.currentItem():
                    try:
                        ev,_=__import__("core").parse_log((selected()/"Eventos.jsonl").read_bytes());valid=bool(ev);closed=ev[-1]["tipo"] in ("encerramento","encerramento_recuperado")
                        if closed:ready=finalizacao.collection_progress(selected())["estado"]==finalizacao.READY
                    except Exception:pass
                for b in (refreshbtn,emitbtn,checkbtn,btcbtn):b.setEnabled(valid and closed)
                compbtn.setEnabled(ready);recoverbtn.setEnabled(valid and not closed)
                folderbtn.setEnabled(li.currentItem() is not None)
                if not li.currentItem():details.setPlainText(tr("Nenhuma sessão encontrada. Adicione um dossiê ou altere a busca."))
                elif valid and not closed:details.setPlainText("Sessão interrompida. Use Recuperar selecionada.")
                else:show_details()
            li.currentItemChanged.connect(selection_changed);statefilter.currentIndexChanged.connect(lambda _:fill())
            fill();selection_changed();apply(dlg)
            if embedded:return dlg
            dlg.exec()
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
                for title,url in [("ITI VALIDAR",editorial.ITI),("Verificar FreeTSA",editorial.FREETSA),("OpenTimestamps",editorial.OTS)]:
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
    app=QApplication(sys.argv[:1]);configure(app)
    icon=Path(__file__).with_name("Evidence.ico")
    if icon.is_file():app.setWindowIcon(QIcon(str(icon)))
    app.setQuitOnLastWindowClosed(False)
    theme(app,prefs.get("theme","system"))
    lock=None
    try:
        if not smoke:lock=Lock(state_dir()/".app.lock")
        w=Window();w.show()
        if test_hook:QTimer.singleShot(0,lambda:test_hook(w))
        if smoke and not test_hook:QTimer.singleShot(80,app.quit)
        return app.exec()
    except Exception as e:
        QMessageBox.critical(None,"Evidence",str(e));return 1
    finally:
        if lock:lock.close()
if __name__=="__main__":sys.exit(cli())
