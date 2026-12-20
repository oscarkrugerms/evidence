# Evidence 3.2.0 — homologação da candidata

Não publicar nem promover a canal estável antes dos testes físicos. A base é a candidata 3.1.1. Não se trata de certificação de autoria/veracidade de conteúdo. O modelo de armazenamento, algoritmos, assinatura, FreeTSA e Bitcoin permanecem os da base (a versão e o inventário de hashes do código passam a identificar a 3.2.0).

## Testes locais
- 109 testes descobertos: 106 passaram, três pulados nas condições do executor.
- Testes Qt reais em modo offscreen: navegação, perfis, tema, restaurar barra sem bandeja, cancelamento de encerramento, região confirmável/cancelada com imagem sintética e invalidação de resultados no verificador.
- ZIP Linux montado e SHA-256 conferido. Não é homologação de uma instalação física.
- Fluxos de assinatura A1 sintética de regressão; não foi utilizado certificado pessoal.

## Windows 11 / Linux Mint XFCE (X11)
- [ ] Atalho, instalação/atualização da candidata, preservação da versão anterior e dos dossiês.
- [ ] Início: perfis recomendado/local/personalizado, pasta extensa, DPI 100%/150%, janela pequena, tema claro/escuro/sistema e teclado.
- [ ] Captura integral, região com zoom/setas/Enter/Esc, múltiplos monitores; confirmar correspondência exata dos pixels.
- [ ] Barra flutuante, restauração após ocultar, atalhos F7–F11, modo web sem depender de atalho global, recuperação após interrupção.
- [ ] Observações em captura anterior, próxima e sessão; revisar seleção, conferir que capturas desmarcadas continuam no ZIP.
- [ ] Vídeo e sessão híbrida: MP4 íntegro dentro do ZIP, sem duplicação externa.
- [ ] Local e online: verificar etapas, cancelamento de assinatura, falha de rede, emissão FreeTSA, BTC opcional.
- [ ] Central: busca, filtro, dossiê antigo, recuperação, abrir pasta e documentos.
- [ ] Verificador: PDF + ZIP correspondente, MP4 externo, ZIP isolado, pasta, arquivos adulterados, alteração de entrada e exportação HTML/PDF.
- [ ] A1 real Windows/Linux e A3 opcional Windows, ITI VALIDAR manual.
- [ ] Interface em inglês: os novos rótulos principais são traduzidos; textos técnicos e algumas mensagens antigas permanecem em português.
- [ ] Windows Smart App Control permanece ativo. Não enfraquecer proteções para instalar.

## Limites
A região usa a imagem lógica integral na área disponível do monitor primário, não uma sobreposição nativa independente em cada monitor. Conferir DPI e disposições físicas. A aparência do sistema é escolhida na aplicação do tema, não segue automaticamente toda alteração do sistema durante a sessão. Não há novo serviço pago ou alteração de política de atualização; builds são artefatos de homologação.
