# Evidence 3.2.4 — Guia rápido

## Português

1. Baixe o instalador oficial nos Releases e verifique SHA-256. Use Verificar atualizações para consultar releases estáveis. Instalação automática exige manifesto Ed25519 e confiança prévia; sem isso, instale manualmente. Não é necessário Git Bash na instalação normal. O instalador inclui Python e bibliotecas, mas FFmpeg/FFprobe e OpenSSL CLI continuam externos; a tela Diagnóstico indica as dependências.
2. Escolha Capturas, Vídeo, Híbrida ou Páginas web e a pasta do seu caso. Informe responsável e finalidade; não use dados fictícios em relatórios reais.
3. A barra flutuante permite capturar tela/região, registrar observação e encerrar. Ao encerrar normalmente, confira o MP4. Após interrupção, a recuperação tenta gerar um MP4 parcial com os primeiros segmentos legíveis. O resultado pode excluir trechos e não comprova continuidade. Não há áudio.
4. No botão Web, escolha captura remota (FreeTSA), captura integral local (Edge/Chromium) ou importação HTML/WACZ. A URL pública é enviada à FreeTSA somente após confirmar. A captura integral usa contexto próprio sem login; conteúdo dinâmico, lazy-load e redirecionamentos podem limitar o resultado. SingleFile/Webrecorder: use as ferramentas em seu navegador, salve HTML/WACZ e importe durante a sessão. Não se executa o arquivo importado.
5. Ao encerrar, com FreeTSA e assinatura habilitados, escolha o certificado A1/A3 do Windows ou PFX/P12 no Linux Mint. Nenhuma chave privada é exportada. Se a emissão não for possível, a Central de sessões permite continuar depois.
6. Na pasta de saída: PDF assinado, um único pacote EvidenciasID*.zip (originais, relatório de coleta sem assinatura e MP4 quando produzido). Auditoria guarda originais, segmentos MKV, eventos e comprovantes. Preserve tudo; não substitua originais por impressões.
7. Verificador independente (menu Iniciar após instalação) abre somente a tela de verificação, sem coleta. Selecione PDF e, opcionalmente, ZIP/MP4. Exporte HTML ou PDF de conferência; ele não possui firma própria. Use ITI VALIDAR para assinatura ICP-Brasil quando aplicável.
8. Diagnóstico e ajuda: registre erros sem enviar dados de clientes para o GitHub.

## Linux Mint

Instalação x64, XFCE/X11 e reversão: [README](README.md#linux-mint-223-xfce-x64-x11). Certificado A1 por PFX/P12; A3 apenas Windows. O verificador confere PDF assinado, ZIP de evidências (MP4 interno ou avulso opcional).
## 3.2.4 — candidata Windows

- O relatório final inclui índice de anexos e reprodução visual de até 24 páginas dos PDFs remotos incorporados. Para verificar assinaturas use o original no ZIP. Imagens pendentes, respostas HTTP e redirecionamentos exigem conferência visual.
- A consulta OCSP complementar distingue os motivos de rejeição temporal. Uma resposta inconclusiva não comprova revogação. Os dados técnicos permanecem nos anexos. A CRL e o carimbo têm verificações próprias.
- Se o gravador parar, encerre a sessão e inicie outra para retomar. O MP4 parcial usa apenas a sequência inicial íntegra. A opção de conferir quadros compara em ordem hashes SHA-256 de quadros decodificados em YUV420p. Ela não atesta a continuidade da captura nem compara o tempo de apresentação.

