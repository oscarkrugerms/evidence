# Evidence 3.2.0 — Guia rápido / Quick start

## Português

1. Baixe o instalador oficial nos Releases e verifique SHA-256. Se já possui 2.5+, use Verificar atualizações. Não é necessário Git Bash na instalação normal. O instalador inclui Python e bibliotecas, mas FFmpeg/FFprobe e OpenSSL CLI continuam externos; a tela Diagnóstico indica as dependências.
2. Escolha Capturas, Vídeo, Híbrida ou Páginas web e a pasta do seu caso. Informe responsável e finalidade; não use dados fictícios em relatórios reais.
3. A barra flutuante permite capturar tela/região, registrar observação e encerrar. Em vídeo/híbrida o MP4 é obrigatório. Não há áudio.
4. No botão Web, escolha captura remota (FreeTSA), captura integral local (Edge/Chromium) ou importação HTML/WACZ. A URL pública é enviada à FreeTSA somente após confirmar. A captura integral usa contexto próprio sem login; conteúdo dinâmico, lazy-load e redirecionamentos podem limitar o resultado. SingleFile/Webrecorder: use as ferramentas em seu navegador, salve HTML/WACZ e importe durante a sessão. Não se executa o arquivo importado.
5. Ao encerrar, com FreeTSA e assinatura habilitados, escolha o certificado A1/A3 do Windows ou PFX/P12 no Linux Mint. Nenhuma chave privada é exportada. Se a emissão não for possível, a Central de sessões permite continuar depois.
6. Na pasta de saída: PDF assinado, um único pacote EvidenciasID*.zip (originais, relatório de coleta sem assinatura e MP4 quando produzido). Auditoria guarda originais, segmentos MKV, eventos e comprovantes. Preserve tudo; não substitua originais por impressões.
7. Verificador independente (menu Iniciar após instalação) abre somente a tela de verificação, sem coleta. Selecione PDF e, opcionalmente, ZIP/MP4. Exporte HTML ou PDF de conferência; ele não possui firma própria. Use ITI VALIDAR para assinatura ICP-Brasil quando aplicável.
8. Diagnóstico e ajuda: registre erros sem enviar dados de clientes para o GitHub.

## English

1. Install the official Windows package from Releases and verify its SHA-256. Existing 2.5+ installations can use Check updates. The installer contains Python and its packages; external FFmpeg/FFprobe and OpenSSL CLI remain required for video and timestamp validation.
2. Select screenshots, video, hybrid or web mode, a case folder, operator and purpose. Video and hybrid sessions preserve original MKV segments and generate a consolidated MP4.
3. Use Web to request a public URL capture from FreeTSA (only after explicit consent), capture a public page in a separate local Edge browser context, or import HTML/WACZ exported from SingleFile/Webrecorder. Imported files are not automatically authenticated or executed.
4. Finish the session. If enabled, choose a Windows digital certificate. If timestamping/signing fails, preserve the dossier and retry in Session centre.
5. Keep the signed PDF and evidence ZIP (including MP4), together with the Audit directory. The independent verifier checks the signed references to the ZIP and MP4, and exports a verification HTML or PDF report.
6. Use Português / English and reopen Evidence to change the principal interface labels, or `runtime/pythonw.exe -Es start_gui.py --lang en`. The English presentation is partial: reports, technical records, several dialogs and error/status messages are still Portuguese.
7. Never send client evidence to a public repository or share tokens/private URLs. No background service or subscription is required.

Official releases: https://github.com/oscarkrugerms/evidence/releases

## Linux Mint

Instalação x64, XFCE/X11 e reversão: [README](README.md#linux-mint-223-xfce-x64-x11). Certificado A1 por PFX/P12; A3 apenas Windows. O verificador confere PDF assinado, ZIP de evidências (MP4 interno ou avulso opcional).
