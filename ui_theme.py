"""Shared, dependency-free Qt presentation helpers (no evidence mutations)."""
def theme(app, mode="system"):
    from PySide6.QtGui import QPalette
    app.setStyle("Fusion")
    dark = mode == "dark" or (mode == "system" and app.palette().color(QPalette.ColorRole.Window).lightness() < 128)
    bg, panel, ink, muted, line, accent, hover = (
        ("#172331","#233448","#edf3f8","#b8cad9","#506479","#dca477","#354861") if dark else
        ("#f2f5f8","#ffffff","#18354c","#526779","#c4d0d9","#94603d","#f5e9df"))
    app.setStyleSheet(f"""
    QWidget {{ background:{bg}; color:{ink}; font-size:10.5pt; }}
    QLabel {{ background:transparent; }}
    QLabel#heading {{ font-size:25pt; font-weight:700; }}
    QLabel#section {{ font-size:14pt; font-weight:700; }}
    QLabel#muted {{ color:{muted}; }}
    QLabel#warning {{ background:{hover}; border:1px solid {accent}; padding:9px; border-radius:6px; }}
    QLabel#live {{ color:{ink}; font-weight:700; font-size:12pt; }}
    QFrame#card {{ background:{panel}; border:1px solid {line}; border-radius:9px; }}
    QLineEdit,QPlainTextEdit,QComboBox,QListWidget {{ background:{panel}; border:1px solid {line}; border-radius:5px; padding:6px; selection-background-color:#a66a42; selection-color:white; }}
    QPushButton {{ background:{panel}; border:1px solid {line}; border-radius:6px; padding:7px 12px; font-weight:600; }}
    QPushButton:hover,QPushButton:checked {{ border-color:{accent}; background:{hover}; }}
    QPushButton#primary {{ background:#18354c; color:white; border:1px solid #52718b; padding:10px; }}
    QPushButton#primary:hover {{ background:#294d68; }}
    QPushButton#danger {{ background:#8c3030; color:white; border:1px solid #8c3030; }}
    QPushButton#primary:disabled,QPushButton:disabled {{ color:{muted}; background:{bg}; border-color:{line}; }}
    QPushButton:focus,QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus,QListWidget:focus {{ border:2px solid {accent}; }}
    QCheckBox {{ spacing:8px; }}
    QScrollArea {{ border:0; }}
    QToolTip {{ background:{panel}; color:{ink}; border:1px solid {line}; }}
    """)

def open_local(path):
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
