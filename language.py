"""English interface labels for entry points. Audit vocabulary stays stable."""
import os
EN={
"Modalidade":"Mode","Responsável":"Operator","Caso / processo":"Case / reference","Finalidade":"Purpose","Pasta do caso":"Case folder",
"Capturas de tela":"Screenshots","Gravação contínua (sem áudio)":"Screen recording (no audio)","Sessão híbrida (sem áudio)":"Hybrid session (no audio)","Páginas web (FreeTSA / arquivos web)":"Web pages (FreeTSA / web archives)",
"Aquisição e preservação de evidências digitais  ·  Processamento local":"Digital evidence acquisition and preservation · Local processing",
"O que será documentado?":"What will be documented?","Escolher…":"Choose…",
"Preservar também a tela integral ao capturar região":"Preserve full-screen context with region captures",
"MP4 gerado automaticamente ao encerrar (sem áudio)":"MP4 generated automatically on completion (no audio)",
"Certificação temporal FreeTSA (internet)":"FreeTSA timestamping (internet)",
"Bitcoin / OpenTimestamps (opcional; pode demorar)":"Bitcoin / OpenTimestamps (optional, may take time)",
"Consultar referências públicas de horário NTP":"Consult public NTP time references",
"Assinar PDF ao encerrar (FreeTSA; solicitar certificado)":"Sign PDF on completion (FreeTSA; choose certificate)",
"Iniciar sessão de coleta":"Start acquisition session","Pronto para iniciar.":"Ready to start.",
"Recuperar sessão interrompida":"Recover interrupted session","Verificar pasta / ZIP":"Verify folder / ZIP","Central de sessões":"Session centre","Selagem avulsa / anterior":"Seal existing evidence","Verificar atualizações":"Check updates","Verificar PDF sem dossiê":"Verify standalone PDF","Verificador independente":"Independent verifier",
"Evidence — Verificador independente":"Evidence — Independent verifier","Conferir PDF, ZIP e MP4":"Verify PDF, ZIP and MP4","O PDF deve ser o relatório digital assinado. ZIP e MP4 são opcionais.":"Choose the digitally signed report. ZIP and MP4 are optional.",
"Relatório PDF":"PDF report","Pacote de evidências":"Evidence package","Vídeo consolidado":"Consolidated video","Selecionar…":"Browse…",
"Consultar também Bitcoin pela internet (opcional)":"Also check Bitcoin online (optional)","Verificar":"Verify","Exportar HTML":"Export HTML",
"Tela":"Screen","Região":"Region","Web":"Web","Observação":"Note","Ocultar":"Hide","Encerrar":"Finish","●  Sessão em andamento":"●  Session in progress",
"Capturar URL remota (FreeTSA)":"Capture remote URL (FreeTSA)","Capturar página integral (Edge local)":"Capture full page (local Edge)","Importar HTML / WACZ":"Import HTML / WACZ","Voltar à sessão":"Back to session",
"Preservação de páginas web":"Web page preservation","Aguardar renderização adicional (mais lento)":"Wait for additional rendering (slower)","Consultar também HTTP/TLS diretamente (HEAD, sem seguir redirecionamentos)":"Also request HTTP/TLS metadata (HEAD, no redirects)",
"Diagnóstico / dependências":"Diagnostics / dependencies","Português / English":"Português / English",
"A coleta abrange todos os monitores. Feche informações alheias ao caso. A ancoragem envia compromissos criptográficos, não imagens. Com FreeTSA e assinatura marcadas, o certificado será solicitado ao encerrar. Bitcoin é opcional.":"Screen collection covers all monitors. Close unrelated information. Timestamping sends cryptographic commitments, not images. A certificate is requested at completion if enabled. Bitcoin is optional.",
"Captura remota envia somente a URL pública à FreeTSA. Nunca informe links privados, credenciais ou tokens. Arquivos importados não são certificados na origem.":"Remote capture sends the public URL to FreeTSA. Never enter private links, credentials or tokens. Imported files are not independently certified at source."
}
def tr(text):return EN.get(text,text) if os.environ.get("EVIDENCE_LANG")=="en" else text
def apply(widget):
    from PySide6.QtWidgets import QWidget,QComboBox,QLineEdit,QPlainTextEdit
    for w in [widget,*widget.findChildren(QWidget)]:
        if hasattr(w,"text") and hasattr(w,"setText") and not isinstance(w,QLineEdit):
            old=w.text()
            if isinstance(old,str) and tr(old)!=old:w.setText(tr(old))
        if isinstance(w,QComboBox):
            for i in range(w.count()):w.setItemText(i,tr(w.itemText(i)))
        if isinstance(w,(QLineEdit,QPlainTextEdit)):w.setPlaceholderText(tr(w.placeholderText()))
        if w.windowTitle():w.setWindowTitle(tr(w.windowTitle()))
EN.update({
"Início":"Home","Sessões":"Sessions","Ajustes":"Settings","Candidata":"Candidate","Nova coleta":"New collection",
"Imagens avulsas":"Still images","Vídeo MP4":"MP4 video","Vídeo e imagens":"Video and images","URL pública ou arquivo web":"Public URL or web archive",
"Recomendado · FreeTSA e assinatura":"Recommended · FreeTSA and signing","Local · sem consultas externas":"Local · no external queries","Personalizado":"Custom",
"Perfil de certificação":"Certification profile","Opções avançadas":"Advanced options","Preferências e ferramentas":"Preferences and tools","Aparência":"Appearance",
"Sistema":"System","Claro":"Light","Escuro":"Dark","Restaurar controles da coleta":"Restore collection controls","Eventos da última sessão":"Last session events",
"A captura de tela inclui todos os monitores. A certificação temporal envia hashes; captura web remota envia a URL pública.":"Screen capture covers all monitors. Timestamping sends hashes; remote web capture sends the public URL.",
"Coleta ativa. Restaure os controles para continuar.":"Collection active. Restore controls to continue.",
"Selecionar região":"Select region","Arraste para selecionar · roda: zoom · Enter: confirmar · Esc: cancelar":"Drag to select · wheel: zoom · Enter: confirm · Esc: cancel",
"Confirmar região":"Confirm region","Cancelar":"Cancel","Região selecionada: ":"Selected region: ","Encerrar sessão":"Finish session","Encerrar a coleta e preparar os arquivos?":"Finish collection and prepare files?",
"Consolidando vídeo MP4…":"Consolidating MP4 video…","Consultando referências temporais…":"Checking time references…","Gerando relatório e pacote de evidências…":"Preparing report and evidence package…",
"Sessão preservada":"Session preserved","Abrir pasta":"Open folder","Fechar":"Close","Selecionar todas":"Select all","Desmarcar todas":"Deselect all","selecionadas":"selected",
"Buscar sessão, caso ou pasta…":"Search session, case or folder…","Recuperar selecionada":"Recover selected",
"Conferir evidências":"Verify evidence","Arraste arquivos ou selecione o PDF assinado, ZIP, MP4 ou uma pasta. Nenhum documento é enviado automaticamente.":"Drop files or select signed PDF, ZIP, MP4 or a folder. No document is automatically uploaded.",
"Pasta do dossiê":"Dossier folder","Selecionar pasta":"Select folder","Selecionar arquivo":"Select file","Aguardando arquivos.":"Waiting for files.","Detalhes técnicos":"Technical details","Exportar PDF":"Export PDF",
"Arquivos alterados. Execute nova verificação.":"Inputs changed. Run verification again.","Selecione os arquivos ou a pasta.":"Select files or a folder.","Use pasta isoladamente; para verificar MP4 externo, selecione também o PDF.":"Use a folder alone; to verify a separate MP4, also select the PDF.",
"Conferindo integridade; aguarde…":"Checking integrity…","Conferência concluída. Confira o alcance de cada validação abaixo.":"Check complete. Review the scope of each validation below.","Falha na conferência: ":"Verification failed: ","Pasta para relatório de verificação":"Verification report folder",
"Conferindo registros; aguarde…":"Checking records…","Capturas de tela\nImagens avulsas":"Screenshots\nStill images"
})

EN.update({"Escolha como documentar o fato, indique a pasta do caso e inicie. Os arquivos originais serão preservados.":"Choose how to document the event, select the case folder and start. Originals will be preserved.",
"Arraste · roda: zoom · setas: mover · Enter: confirmar · Esc: cancelar":"Drag · wheel: zoom · arrows: pan · Enter: confirm · Esc: cancel",
"Vincular à:":"Link to:","Selecione uma captura para visualizar":"Select a screenshot to preview","Todas as sessões":"All sessions","Encerradas":"Completed","Interrompidas":"Interrupted","Nenhuma sessão encontrada. Adicione um dossiê ou altere a busca.":"No sessions found. Add a dossier or change the search."})
