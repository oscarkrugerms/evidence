# Evidence

[![Testes](https://github.com/oscarkrugerms/evidence/actions/workflows/ci.yml/badge.svg)](https://github.com/oscarkrugerms/evidence/actions/workflows/ci.yml) [![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue)](LICENSE)

Aplicativo local para aquisição, preservação e documentação de evidências digitais no Windows 11 x64 e Linux Mint 22.3 XFCE x64 (X11).

**Versão atual:** 3.2.4 — candidata; homologação física Windows e Linux Mint pendente.

## Recursos

- Sessões com capturas de tela, vídeo contínuo ou ambas, com barra flutuante e atalhos de teclado.
- Registro encadeado de eventos, inventário SHA-256 e preservação dos arquivos originais.
- Conferência NTP, ancoragem FreeTSA (RFC 3161) e OpenTimestamps opcional; verificação cruzada Bitcoin em duas fontes públicas.
- Relatório PDF com anexos internos e assinatura digital CMS por certificado disponível no repositório do Windows (A1/A3) ou arquivo PFX/P12 (A1 no Linux).
- PDF imediato assinado após FreeTSA conferido, sem esperar Bitcoin; PDF complementar com vínculo SHA-256 ao anterior, recuperação e verificador independente.

O programa não instala serviço residente, não exige assinatura mensal e não envia os arquivos de evidência aos servidores de ancoragem. O serviço público gratuito não possui SLA; a confirmação depende de terceiros e da blockchain. A verificação por APIs públicas não equivale à validação da rede por nó Bitcoin próprio. A assinatura digital e a ancoragem não autenticam, isoladamente, a origem do conteúdo exibido.

## 3.2.4 — candidata Windows

- O relatório final inclui índice de anexos e reprodução visual de até 24 páginas dos PDFs remotos incorporados. Para verificar assinaturas use o original no ZIP. Imagens pendentes, respostas HTTP e redirecionamentos exigem conferência visual.
- A consulta OCSP complementar distingue os motivos de rejeição temporal. Uma resposta inconclusiva não comprova revogação. Os dados técnicos permanecem nos anexos. A CRL e o carimbo têm verificações próprias.
- Se o gravador parar, encerre a sessão e inicie outra para retomar. O MP4 parcial usa apenas a sequência inicial íntegra. A opção de conferir quadros compara em ordem hashes SHA-256 de quadros decodificados em YUV420p. Ela não atesta a continuidade da captura nem compara o tempo de apresentação.


O navegador local registra o status HTTP e a URL final. Em caso de bloqueio, confira a imagem da resposta antes de usá-la. Na recuperação, um MP4 parcial pode reunir os primeiros segmentos decodificáveis. Os originais permanecem no dossiê. Consulte o [histórico](CHANGELOG.md) para orientações de atualização.

## Novidades 3.2.2

Correções da homologação EVD-17 a EVD-29. Para conferir localmente um dossiê ou ZIP no Linux, use uma cópia confiável do verificador distribuído: `sh Verificar.sh /caminho/do/dossie-ou.zip`. A conferência é relativa ao manifesto, não valida a assinatura pessoal ou a origem web. A rolagem automática é limitada e não garante completude de páginas dinâmicas.

## Novidades 3.2.1

- Destino explícito, Central e Verificador navegáveis em janelas menores, relatório com títulos vinculados ao texto e acesso direto aos arquivos locais preservados.
- Interface em português brasileiro, sem seletor de idioma.
- Atualização automática permanece bloqueada até existir chave pública autenticada e manifesto assinado.

## Novidades 3.2.0

- Navegação Início / Sessões / Verificar / Ajustes, perfis de certificação e tema claro/escuro/sistema.
- Região com zoom e confirmação; observações vinculáveis a capturas anteriores; controles restauráveis mesmo sem bandeja.
- Verificador unificado com arrastar arquivos, invalidação de resultados antigos e seleção de ZIP correspondente.

## Novidades 3.1.1

Versão candidata: testes físicos Windows e Linux Mint ainda pendentes.
O ZIP inclui os comprovantes disponíveis antes de seu fechamento em `Certificacao/`;
o próprio PDF assinado fica exclusivamente fora do ZIP. A referência SHA-256
vincula os bytes exatos do ZIP. O MP4 permanece dentro do ZIP e na auditoria.
MP4 recuperado é identificado como recuperação, sem afirmação de continuidade.

A atualização automática exige manifesto Ed25519 e chave pública autenticada
previamente. Até essa configuração, a interface oferece a página oficial de
release para instalação manual. Veja [SECURITY.md](SECURITY.md).


- Um único ZIP de evidências com originais, relatório de coleta sem assinatura, manifesto e MP4 (se produzido). O PDF final assinado fica fora do ZIP e contém seu SHA-256 e o do MP4 dentro do ZIP. O ZIP não é alterado após a assinatura.
- SHA-256, tamanho e duração (vídeo) destacados no início do relatório.
- Verificador independente aceita PDF assinado, ZIP de evidências e MP4 separados.
- Linux Mint: X11, PySide6, FFmpeg, atalhos globais, Chromium isolado, A1 por PKCS#12, instalação por usuário e atualizações verificadas. A3 continua no Windows; não é suportado no Linux. Wayland e outras distribuições não homologados.

## Instalação

Evidence é gratuito e não requer conta. A distribuição Windows x64 e Linux Mint XFCE x64 está em homologação.

- **Instalador Windows:** quando publicado nos [Releases](https://github.com/oscarkrugerms/evidence/releases), baixe o arquivo `Evidence-3.2.4-win64-setup.exe` e confira seu SHA-256. Inclui Python e dependências Python. Não exige instalação de Python no sistema. Sem assinatura de código do instalador; o Windows pode exibir aviso de editor desconhecido.
- **OpenSSL 3.x:** necessário para RFC 3161. Evidence localiza o OpenSSL do Git for Windows (instalação padrão) ou no PATH; instale [Git for Windows](https://gitforwindows.org/) gratuitamente caso necessário. Não altera o repositório de certificados do Windows. Sem OpenSSL, captura e fluxo Bitcoin continuam disponíveis.
- **FFmpeg/FFprobe:** para gravação, instale a partir de [ffmpeg.org/download.html](https://ffmpeg.org/download.html) e mantenha ambos no PATH ou em `%LOCALAPPDATA%/FFmpeg`. Não são incluídos no instalador. Capturas de tela funcionam sem eles.
- **Atualizações:** o Evidence consulta apenas releases estáveis. A instalação integrada exige manifesto SHA-256 assinado em Ed25519, chave pública confiável provisionada independentemente, tamanho e hash do pacote conferidos (e digest GitHub quando disponível). Sem essa chave ou assinatura, oferece instalação manual pela release oficial. O manifesto e o hash não equivalem a Authenticode; não desative o Smart App Control. Veja [SECURITY.md](SECURITY.md).
- **Desinstalação:** pela lista de aplicativos do Windows, para instalações realizadas pelo EXE. O desinstalador arquiva os arquivos do programa; não apaga dossiês, preferências ou o ambiente virtual anterior.

### Instalação a partir do código

Python 3.12 no Windows 11. FFmpeg/FFprobe são usados para vídeo.

Extraia o pacote de distribuição em uma pasta temporária, feche a versão anterior e execute:

```bash
python install_evidence.py
```

O instalador mantém um backup técnico e utiliza o runtime próprio ou o ambiente virtual exclusivo de `%LOCALAPPDATA%/PDFTools/Evidence`. Não modifica dossiês nem outras ferramentas PDFTools.

Para iniciar, use **Evidence** no menu Iniciar ou `Abrir-Evidence.cmd` na pasta de instalação. A 3.0.1 usa o `pythonw.exe` do runtime embarcado com `start_gui.py`, mantendo o ícone próprio e o verificador independente. O launcher .NET sem assinatura da 3.0.0 é arquivado no backup, não executado. A CI verifica a assinatura Authenticode dos interpretadores e testa os atalhos; não altera as políticas do Windows nem garante compatibilidade com todas elas. O instalador ainda não possui assinatura de código própria. Em caso de falha, consulte `instalacao-diagnostico.log` e `Evidence-inicializacao.log`; revise os caminhos antes de compartilhar. Para migrar de versões até 3.0.0, execute o instalador manualmente (o atualizador antigo ainda espera `Evidence.exe` para reabrir o aplicativo).

## Desenvolvimento e testes

Em uma cópia local do código:

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
python -m pip install opentimestamps-client
python -m unittest discover -s tests -v
python evidence_gui.py --smoke
```

A versão 2.5.0 adiciona atualização integrada; desde a 2.4.1, Evidence usa FreeTSA por padrão, mantém Bitcoin como opção explícita e adiciona launcher Windows, status separados, horários UTC/local e versões de aquisição/emissão. Consulte TESTES.txt para os resultados locais e GitHub Actions para os resultados da compilação Windows. A autenticação real A1/A3, a captura Windows e as consultas online precisam de homologação em ambiente Windows. Consulte [LEIA-ME.txt](LEIA-ME.txt) e [TESTES.txt](TESTES.txt).

## FreeTSA e ancoragem Bitcoin opcional

1. Mantenha **Certificação temporal FreeTSA** habilitada. Se desejar Bitcoin, marque a opção correspondente (desmarcada por padrão, inclusive após migrar preferências antigas). Não há consulta Bitcoin automática ao abrir o programa. São enviados apenas compromissos SHA-256 (e nonce para FreeTSA); os dados originais permanecem locais.
2. Encerre a coleta para emitir automaticamente com FreeTSA e assinatura habilitadas; caso pendente, abra **Central de sessões → Emitir PDF (FreeTSA)**. Se o carimbo for conferido (hash, nonce, assinatura CMS, finalidade e cadeia do certificado fixado), selecione A1/A3. O PDF imediato é publicado antes de solicitar seus próprios comprovantes externos. A solicitação pode levar alguns segundos, sem depender de inclusão em bloco.
3. **Atualizar FreeTSA** não acessa Bitcoin; use **Consultar Bitcoin** explicitamente para solicitar/atualizar OpenTimestamps e as duas fontes. Com seis confirmações e concordância das duas fontes, **Complementar Bitcoin** gera outro PDF assinado, com as provas disponíveis e os hashes dos PDFs anteriores. Nenhum PDF existente é sobrescrito. O comprovante do próprio PDF sempre fica separado na auditoria. A emissão imediata não envia nem consulta OTS; qualquer prova anterior permanece intacta.
4. Dossiês antigos podem receber FreeTSA agora: o novo genTime não retroage à coleta. O relatório indica UTC, horário local no fuso registrado, intervalo desde o fim local e proximidade (até 60 s) ou certificação posterior. Esse limiar é descritivo, não autentica o relógio local. Provas anteriores permanecem válidas segundo seus próprios critérios.

O FreeTSA é um serviço externo gratuito não qualificado, sem SLA. A implementação valida com OpenSSL e usa impressões digitais DER fixadas da raiz e do certificado TSA publicadas pelo provedor, sem confiar automaticamente em certificados recebidos. Na emissão 2.6.0, a CRL assinada é consultada e verificada quando disponível; ausência de resposta é registrada como inconclusiva. Uma revogação identificada impede a emissão. A partir da 3.0.0 há também consulta OCSP, quando disponível. Rotação de certificado exige atualização auditada do aplicativo. A confiança na origem dessas impressões digitais é a publicação oficial do provedor; não se trata de raiz ICP-Brasil nem de auditoria independente do relógio. A ancoragem mostra existência do compromisso até o horário indicado, não garante a autenticidade do conteúdo remoto.

Diagnóstico opcional com dados fictícios: `python rfc3161.py --teste-online` (envia apenas o hash da amostra aleatória).

## Segurança e contribuição

Nunca inclua dossiês de clientes, capturas reais, vídeos, certificados, chaves privadas ou preferências locais no Git. Utilize somente dados fictícios em testes. O arquivo `.gitignore` é uma camada adicional, não substitui a revisão de todos os arquivos antes de publicar.

O código próprio do Evidence é disponibilizado gratuitamente sob a [licença MIT](LICENSE), inclusive para uso comercial, modificação e redistribuição, preservados os avisos da licença. As dependências externas conservam suas próprias licenças. Nenhuma assinatura mensal é exigida pelo Evidence.

Consulte [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) e [CHANGELOG.md](CHANGELOG.md). Disponibilize apenas dados fictícios em contribuições e relatos públicos.

## Dependências e distribuição

Veja [THIRD_PARTY.md](THIRD_PARTY.md) para referências de código e licenças das dependências empacotadas.

## Referências

- [FreeTSA — política, certificados e limites](https://www.freetsa.org/freetsa.html)
- [RFC 3161](https://www.rfc-editor.org/rfc/rfc3161)
- [OpenSSL ts](https://docs.openssl.org/3.5/man1/openssl-ts/)
- [OpenTimestamps](https://opentimestamps.org/)
- [Cliente oficial OTS](https://github.com/opentimestamps/opentimestamps-client)
- [Esplora API](https://github.com/Blockstream/esplora/blob/master/API.md)
- [Mempool API](https://mempool.space/docs/api/rest)
- [FFmpeg](https://ffmpeg.org/documentation.html)

### Validação independente (2.6.0)

O PDF assinado contém resumo editorial, comprovantes RFC 3161, resultado da consulta CRL, manifesto, cadeia de eventos e originais das capturas selecionadas e seus contextos até o limite agregado de 48 MiB. Os demais originais permanecem no dossiê. O HTML de consulta não tem assinatura própria. O ITI VALIDAR confere a assinatura quando aplicável; a FreeTSA permite conferir TSQ/TSR; OpenTimestamps permite conferir OTS quando disponível. O QR abre o portal ITI, não é um QR de validação individual. O verificador local de PDF dispensa o dossiê para os elementos incorporados. Não há envio automático de capturas ou URLs a terceiros; a modalidade remota envia apenas a URL pública explicitamente autorizada.

A emissão 2.6.0 também publica Evidencias.zip ao lado do PDF assinado, com todos os originais da coleta. O SHA-256 e tamanho do ZIP constam no PDF assinado; verifique ambos pelo Evidence. Não é uma assinatura CMS separada do ZIP. O ZIP não inclui o PDF final, evitando referência circular.

### Relatório narrativo (2.6.1)

A emissão assinada apresenta declaração institucional antes da linha do tempo e anexos técnicos; a redação depende dos registros e verificações efetivos. Cada emissão gera um ZIP exclusivo, por exemplo `EvidenciasID03ae75f98b1042cd.zip`, com 16 caracteres hexadecimais aleatórios e SHA-256 incorporado ao PDF. O verificador continua aceitando os ZIPs legados Evidencias.zip.

### Emissão e organização (2.6.2)

Com FreeTSA e assinatura habilitadas, o encerramento preserva a coleta, solicita o certificado e emite PDF e ZIP sem abrir a Central. Cancelamento ou indisponibilidade mantém a sessão recuperável para emissão posterior. A pasta principal contém Relatorio-assinado.pdf, o ZIP exclusivo (MP4 dentro do ZIP); HTML e relatórios originais ficam na auditoria. Cópias provisórias antigas só são removidas se idênticas às preservadas. PDFs anteriores não são reescritos. A CRL aceita CRLF/LF equivalentes sem relaxar a verificação criptográfica. MP4 reúne segmentos MKV sem recodificar, preservando os originais.

### Vídeo obrigatório (2.6.3)

Gravações contínuas e sessões híbridas sempre tentam gerar o MP4 ao encerrar normalmente. Não há opção para desabilitar. Capturas estáticas não geram vídeo. Os segmentos MKV originais permanecem na auditoria; o MP4 validado é incluído no ZIP, sem cópia automática na raiz. Se o remux não for confiável, a falha é registrada e exibida; não se publica um vídeo incompleto como válido. Sessões anteriores não são modificadas.

## Novidades da 3.0.0

- Sessões web e botão Web nas modalidades locais: captura pública FreeTSA por API, captura integral Edge local em perfil isolado, importação conservadora HTML/WACZ (SingleFile/Webrecorder).
- Registro HTTP/TLS explícito e redirecionamentos da navegação principal; preservação de PDFs remotos, certificados e artefatos web sem reescrita. Verificação criptográfica conservadora, com reconhecimento de CMS e tokens RFC3161; serviço remoto real precisa de homologação.
- Marcos de cinco minutos, além de início, fim e capturas limitadas por intervalo; relatório de desvios do relógio local.
- OCSP assinado quando disponível, complemento à CRL. Verificador independente no menu Iniciar, também com `Verificador-Evidence.cmd`, conferindo PDF/ZIP/MP4 e exportando relatório HTML ou PDF.
- Diagnóstico de dependências. A opção histórica de inglês parcial foi removida na 3.2.1; interface e relatórios em português.
- Site estático em docs/index.html (a publicação pelo GitHub Pages depende de habilitar Pages).

A distribuição inclui o runtime Python, incluindo Playwright, mas ainda depende de Edge instalado para captura integral, FFmpeg/FFprobe para vídeo e OpenSSL CLI para verificação temporal. Não redistribui os binários externos. O recurso de captura integral tem limites de dimensões e carregamento; HTML/WACZ são importações externas, não automação de extensões. Não alegamos PAdES-LT/LTA: veja o estudo e o modelo de confiança.

**Documentação:** [Guia bilíngue](GUIA.md) · [Metodologia e arquitetura](METHODOLOGY.md) · [Privacidade](PRIVACY.md) · [Segurança](SECURITY.md).


## Linux Mint 22.3 XFCE (x64, X11)

Feche o Evidence antes de instalar. No terminal do Mint:

```bash
echo "$XDG_SESSION_TYPE"  # esperado: x11
sudo apt update
sudo apt install -y python3 python3-venv ffmpeg openssl unzip curl libxcb-cursor0 libegl1 libgl1 xdg-user-dirs
```

Na pasta de download, obtenha **Evidence-3.2.4-linux-x64.zip** e **SHA256SUMS-linux.txt** da mesma release oficial; a release pode ainda estar em homologação. Verifique antes de extrair:

```bash
sha256sum -c SHA256SUMS-linux.txt
# prossiga somente se OK:
mkdir -p evidence-3.2.4-install
unzip Evidence-3.2.4-linux-x64.zip -d evidence-3.2.4-install
cd evidence-3.2.4-install
python3 install_linux.py
```

O instalador usa ambiente virtual próprio e baixa dependências Python e Chromium do Playwright. Se faltarem bibliotecas de sistema, consulte o diagnóstico do Playwright e instale apenas os pacotes necessários; não desative sandbox/AppArmor. Não execute o instalador como root. Atalhos Evidence e Evidence — Verificador serão criados no menu e o atalho Evidence na área de trabalho quando existente. O XFCE pode pedir confirmação de confiança no atalho.

Preferências, índice e logs em `~/.local/share/evidence/state` (ou XDG_DATA_HOME). Código em versões isoladas, com link current. Para abrir:

```bash
"${XDG_DATA_HOME:-$HOME/.local/share}/evidence/evidence"
```

A atualização integrada exige manifesto Ed25519 autenticado, chave pública previamente confiável e SHA-256 dos assets Linux antes de fechar, instalar e reabrir. Se falhar, abra novamente o atalho; veja `state/Atualizacao.log`. Para reverter à última versão preservada (se existir) ou desinstalar, feche o aplicativo:

```bash
BASE="${XDG_DATA_HOME:-$HOME/.local/share}/evidence"
python3 "$BASE/current/install_linux.py" --rollback
# ou, para remover o programa (preservar estado/dossiês):
# python3 "$BASE/current/install_linux.py" --uninstall
```

O A1 solicita arquivo PFX/P12 e senha a cada emissão. A chave não é gravada em arquivo persistente nem exportada do aplicativo; o CMS é produzido por OpenSSL usando descritores anônimos de memória. A conferência offline não confirma confiança ICP-Brasil nem revogação do certificado pessoal; use ITI VALIDAR. A3 no Linux não faz parte do escopo. O Windows mantém o provedor existente.
