## 3.2.4 — candidata Windows

- O relatório final inclui índice de anexos e reprodução visual de até 24 páginas dos PDFs remotos incorporados. Para verificar assinaturas use o original no ZIP. Imagens pendentes, respostas HTTP e redirecionamentos exigem conferência visual.
- A consulta OCSP complementar distingue os motivos de rejeição temporal. Uma resposta inconclusiva não comprova revogação. Os dados técnicos permanecem nos anexos. A CRL e o carimbo têm verificações próprias.
- Se o gravador parar, encerre a sessão e inicie outra para retomar. O MP4 parcial usa apenas a sequência inicial íntegra. A opção de conferir quadros compara em ordem hashes SHA-256 de quadros decodificados em YUV420p. Ela não atesta a continuidade da captura nem compara o tempo de apresentação.

## 3.2.3 — candidata Windows

- A captura local identifica respostas HTTP sem sucesso e registra a URL final. A consulta HEAD é separada da captura remota. Confira sempre a imagem, inclusive em respostas 200.
- Na recuperação, o Evidence tenta gerar um MP4 parcial com a sequência inicial legível de MKVs, sem preencher lacunas. Não descarte os originais. A continuidade e a aquisição de arquivos encontrados fora do diário permanecem incertas.
- Detalhes copiáveis em falhas, nomes ausentes ou adicionais, explicação de relógio e OCSP inconclusivo, orientação para nova tentativa após reconexão.
- Nova conferência do instalador antes de fechar o aplicativo. A atualização automática depende de chave independente e manifesto assinado. Para emissão pelo mantenedor, use `python update_auth.py sign SHA256SUMS.txt SHA256SUMS.txt.sig privada.pem` em ambiente privado e confira com `python update_auth.py verify SHA256SUMS.txt SHA256SUMS.txt.sig publica.pem`. Preserve os bytes exatos do manifesto. Distribua apenas a chave pública por canal independente, com conferência da impressão digital, em `%LOCALAPPDATA%\PDFTools\Evidence-update-trust\public.pem`. A assinatura do manifesto não equivale ao Authenticode. Não desative o Smart App Control.

## 3.2.2 — candidata

- EVD-17/18/19: suíte histórica incluída no pacote, cache de navegador Linux isolado por versão e verificador local independente em shell/Python.
- EVD-20/21/22/23: apresentação em português, confirmação de encerramento acima da barra, detalhes de verificação roláveis e Enter explícito na seleção de região.
- EVD-24/25/26: retry limitado para falhas transitórias FreeTSA, escopo de revogação e distinção entre aquisição e referências temporais.
- EVD-27/28/29: originais remotos intocados, rolagem local limitada com metadados de completude e auditoria de URL recusada sem registrar credenciais.
- Homologação física permanece pendente; A3, ITI, rede indisponível e atualização autenticada não são aprovados por esta revisão.

## 3.2.1 — candidata

- EVD-10: destino absoluto existente obrigatório antes de iniciar a coleta.
- EVD-11/12: Central e Verificador com rolagem e controles utilizáveis em janelas menores.
- EVD-13: títulos unidos ao corpo do relatório; remoção de quebra de página forçada na narrativa.
- EVD-14: acesso ao ZIP local e MP4 da auditoria no encerramento, sem cópias adicionais.
- EVD-15: interface em português brasileiro, preferências antigas de inglês ignoradas.
- EVD-16: documentação de atualização autenticada alinhada ao comportamento real. Chave oficial ainda depende de provisionamento independente pelo mantenedor.
- Homologação física pendente; não publicar como estável.

## 3.2.0 — candidata

- Nova organização da interface, perfis e temas.
- Seleção de região confirmável; recuperação dos controles; notas em qualquer captura já registrada.
- Central pesquisável, verificação unificada e proteção contra exportação de resultado obsoleto.
- Homologação física Windows / Mint pendente. Nenhuma atualização estável publicada.

# Evidence 3.1.1 — candidata (homologação física pendente)

- EVD-01: emissão de sessão recuperada sem alegar continuidade do MP4.
- EVD-02/04: MP4 e provas prévias no ZIP; PDF assinado externo, sem cópia avulsa automática.
- EVD-03: colisões de nomes e nomes reservados rejeitados.
- EVD-05: verificador resume resultado, confere MP4 interno e exporta PDF.
- EVD-06: proxy HTTPS com resolução pública fixada por conexão.
- EVD-07: assinatura Ed25519 do manifesto; atualização automática exige chave confiável.
- EVD-08: atalhos Linux de propriedade reconhecida; preservação dos desconhecidos.
- EVD-09: documentação atualizada. Não promover a estável antes dos testes físicos.

# Evidence 3.1.0 — candidata Windows e Linux Mint

- Publicação simplificada: um ZIP de evidências fechado antes da assinatura (com relatório de coleta sem assinatura e MP4), PDF final assinado separado e MP4 avulso.
- Hashes e identificação do vídeo e ZIP no início do relatório; conferência do ZIP e do MP4 com o PDF assinado.
- Linux Mint 22.3 XFCE/X11: captura, vídeo, atalhos, assinatura A1 PKCS#12, Chromium, instalação e atualização por usuário; A3 continua exclusivamente no Windows.
- CI Linux (Ubuntu 24.04 como base compatível e Xvfb) e Windows; homologação física e validação ITI ainda pendentes.

# Evidence 3.0.1 — distribuição Windows (candidata)

- Inicialização direta pelo Python oficial embarcado, sem binário próprio não assinado obrigatório. Atalhos com ícone, verificador, reabertura e desinstalação atualizados.
- Backup e remoção do launcher legado somente após os testes; dossiês e preferências preservados.
- Diagnósticos persistentes de instalação e inicialização; manifesto de SHA-256 em ASCII/LF.
- CI verifica assinatura Authenticode do runtime, atalhos e preservação dos dados; sem alteração nas políticas Windows.
- Instalador sem assinatura própria; compatibilidade com Smart App Control ainda requer homologação. Migração manual das versões até 3.0.0.

# Evidence 3.0.0 — pacote integrado (em homologação)

- Captura web remota opt-in FreeTSA, captura integral local Edge e importação HTML/WACZ; preservação de originais e verificação de assinaturas reconhecidas.
- Metadados HTTP/TLS e redirecionamentos, eventos e inventário web integrado aos relatórios e ao verificador.
- Marcos externos periódicos de cinco minutos e detecção de inconsistências de relógio; OCSP assinado adicional à CRL.
- Verificador independente (PDF + ZIP + MP4), exportação HTML e diagnóstico das dependências.
- Guia bilíngue, rótulos principais em inglês, metodologia, privacidade e site estático.
- Mantidos todos os modos, MP4 obrigatório, emissão automática, dossiês anteriores e atualização integrada.
- Pendentes: homologação de captura online FreeTSA e Edge real, Windows A1/A3, instalação limpa e conformidade LT/LTA (estudo documentado). FFmpeg/OpenSSL/Edge externos; a interface inglesa é parcial.

Evidence 2.6.3 — MP4 obrigatório

- Gravação contínua e sessão híbrida: MP4 automático ao encerrar normalmente.
- MKV originais preservados; falhas registradas e exibidas.
- Dossiês anteriores não modificados.

Evidence 2.6.2 — emissão imediata, organização e compatibilidade

- FreeTSA + assinatura: certificado solicitado ao encerrar, emissão automática, cancelamento seguro.
- PDF assinado, ZIP exclusivo e MP4 opcional na raiz; HTML na auditoria.
- Metadados do PDF, paginação técnica compacta, CRL compatível com CRLF/LF.
- Dossiês e PDFs legados preservados.

Evidence 2.6.1 — relatório narrativo e ZIP exclusivo

- Redação institucional condicionada aos resultados efetivos de coleta e verificação.
- Pacote EvidenciasID<16 caracteres hexadecimais>.zip exclusivo por emissão, nome e hash registrados no PDF.
- ZIP legado e dossiês anteriores preservados.

# Evidence 2.6.0

- Relatório editorial, linha do tempo, links de validação independente e QR do portal ITI.
- Capturas originais selecionadas e contexto incorporados com conferência de hash e limite agregado de 48 MiB.
- Consulta e verificação de CRL FreeTSA na emissão, com registro de indisponibilidade.
- Verificação independente do PDF sem dossiê e HTML de consulta.
- Bitcoin opcional preservado.

# Histórico de versões

## 2.5.0 — 18/12/2026

- Consulta automática ao abrir, somente releases estáveis, e consulta manual.
- Download autorizado do EXE oficial e manifesto SHA-256, progresso, cancelamento, limites de tamanho, verificação de origem e digest GitHub quando presente.
- Handoff PowerShell isolado, rechecagem SHA-256, espera pelo encerramento do GUI e launcher, instalação com backup e reabertura.
- Sem alterações na coleta, na ancoragem, nos dossiês ou nos demais PDFTools.
- Instalador ainda sem assinatura de código; a confiança de distribuição permanece no GitHub.

## 2.4.1 — 18/12/2026

- FreeTSA por padrão, Bitcoin opcional e sem consultas automáticas ou dependência na emissão imediata.
- Evidence.exe (inicializador Windows .NET), ícone próprio, log de falha, menu Iniciar e atalho desktop opcional.
- UTC e horário local, intervalo desde a coleta, indicação descritiva de certificação próxima/posterior, versões e estados separados.
- Cabeçalho correto da emissão FreeTSA e preservação das provas e PDFs anteriores.
- Testes de regressão, compilação e smoke do launcher no instalador Windows.

## 2.4.0 — 18/12/2026

- Dupla ancoragem FreeTSA RFC 3161 + OpenTimestamps, com validação OpenSSL, nonce, hash e certificados fixados.
- Emissão imediata assinada, sem aguardar bloco; complementação Bitcoin com seis confirmações e referências às emissões anteriores.
- Comprovantes RFC 3161 anexados ao PDF e verificáveis localmente; provas do próprio PDF continuam destacadas na auditoria.
- Preservação de dossiês, backup, registro de falhas e testes com autoridade de teste criptográfica real.
- OpenSSL 3.x externo (Git for Windows); FreeTSA não qualificado, revogação não consultada, sem SLA.

## 2.3.0 — 18/12/2026

- Nome público Evidence.
- Consulta voluntária de versões e canal de homologação no GitHub.
- Central de sessões com estados e diagnóstico OTS/Bitcoin, sem relaxar os requisitos de emissão.
- Código do instalador Windows x64, runtime Python isolado e desinstalador conservador.
- CI de compilação e instalação Windows; FFmpeg/FFprobe permanecem externos.

## 2.2.1 — 18/12/2026

- Correção da leitura e gravação UTF-8 dos testes no Windows.
- Saída UTF-8 dos subprocessos OpenTimestamps e ajuste do teste da DLL OpenSSL.
- Preservação do formato dos dossiês e do procedimento de validação da 2.2.0.
- Instalação e abertura confirmadas pelo mantenedor no Windows 11; a emissão definitiva com ancoragem confirmada e certificado real ainda requer homologação.

## 2.2.0 — 18/12/2026

- Compromisso integral da coleta e consulta a duas fontes públicas Bitcoin.
- Central de sessões e emissão definitiva em duas etapas.
- PDF com anexos técnicos, verificação dos comprovantes e assinatura digital.
- Organização dos originais e da auditoria em subpasta; preservação dos registros anteriores.

A emissão 2.6.0 também publica Evidencias.zip ao lado do PDF assinado, com todos os originais da coleta. O SHA-256 e tamanho do ZIP constam no PDF assinado; verifique ambos pelo Evidence. Não é uma assinatura CMS separada do ZIP. O ZIP não inclui o PDF final, evitando referência circular.
