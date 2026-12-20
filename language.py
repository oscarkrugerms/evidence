"""Interface em português brasileiro; registros e preferências legados permanecem legíveis."""
def tr(text):
    return text

def apply(widget):
    # Compatibility with UI construction call sites; all labels are Portuguese.
    return widget

def configure(app):
    from PySide6.QtCore import QLocale, QLibraryInfo, QTranslator
    QLocale.setDefault(QLocale("pt_BR"))
    translator=QTranslator(app)
    path=QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if translator.load("qtbase_pt_BR",path):
        app.installTranslator(translator)
        app._evidence_pt_translator=translator
