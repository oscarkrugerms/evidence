# Evidence

[![Testes](https://github.com/oscarkrugerms/evidence/actions/workflows/ci.yml/badge.svg)](https://github.com/oscarkrugerms/evidence/actions/workflows/ci.yml) [![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue)](LICENSE)

Aplicativo local para aquisição, preservação e documentação de evidências digitais no Windows 11.

**Versão atual:** 2.4.0 — em homologação no Windows.

## Recursos

- Sessões com capturas de tela, vídeo contínuo ou ambas, com barra flutuante e atalhos de teclado.
- Registro encadeado de eventos, inventário SHA-256 e preservação dos arquivos originais.
- Conferência NTP, dupla ancoragem FreeTSA (RFC 3161) e OpenTimestamps; verificação cruzada Bitcoin em duas fontes públicas.
- Relatório PDF com anexos internos e assinatura digital CMS por certificado disponível no repositório do Windows.
- PDF imediato assinado após FreeTSA conferido, sem esperar Bitcoin; PDF complementar com vínculo SHA-256 ao anterior, recuperação e verificador independente.

O programa não instala serviço residente, não exige assinatura mensal e não envia os arquivos de evidência aos servidores de ancoragem. O serviço público gratuito não possui SLA; a confirmação depende de terceiros e da blockchain. A verificação por APIs públicas não equivale à validação da rede por nó Bitcoin próprio. A assinatura digital e a ancoragem não autenticam, isoladamente, a origem do conteúdo exibido.

## Instalação

Evidence é gratuito e não requer conta. A distribuição Windows x64 está em homologação.

- **Instalador Windows:** quando publicado nos [Releases](https://github.com/oscarkrugerms/evidence/releases), baixe o arquivo `Evidence-2.4.0-win64-setup.exe` e confira seu SHA-256. Inclui Python e dependências Python. Não exige instalação de Python no sistema. Sem assinatura de código do instalador; o Windows pode exibir aviso de editor desconhecido.
- **OpenSSL 3.x:** necessário para RFC 3161. Evidence localiza o OpenSSL do Git for Windows (instalação padrão) ou no PATH; instale [Git for Windows](https://gitforwindows.org/) gratuitamente caso necessário. Não altera o repositório de certificados do Windows. Sem OpenSSL, captura e fluxo Bitcoin continuam disponíveis.
- **FFmpeg/FFprobe:** para gravação, instale a partir de [ffmpeg.org/download.html](https://ffmpeg.org/download.html) e mantenha ambos no PATH ou em `%LOCALAPPDATA%/FFmpeg`. Não são incluídos no instalador. Capturas de tela funcionam sem eles.
- **Atualizações:** use o botão Verificar atualizações; somente consulta o GitHub e abre a página oficial se você autorizar. Não baixa nem executa código automaticamente.
- **Desinstalação:** pela lista de aplicativos do Windows, para instalações realizadas pelo EXE. O desinstalador arquiva os arquivos do programa; não apaga dossiês, preferências ou o ambiente virtual anterior.

### Instalação a partir do código

Python 3.12 no Windows 11. FFmpeg/FFprobe são usados para vídeo.

Extraia o pacote de distribuição em uma pasta temporária, feche a versão anterior e execute:

```bash
python install_evidence.py
```

O instalador mantém um backup técnico e utiliza o runtime próprio ou o ambiente virtual exclusivo de `%LOCALAPPDATA%/PDFTools/Evidence`. Não modifica dossiês nem outras ferramentas PDFTools.

Para iniciar a aplicação instalada, use `Abrir-Evidence.cmd` ou `python evidence_gui.py` no ambiente virtual correspondente.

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

A versão 2.4.0 acrescenta FreeTSA à Central de sessões. O PDF imediato contém comprovantes RFC 3161; atualização Bitcoin permite emitir outro PDF sem modificar o anterior. Consulte TESTES.txt para os resultados locais e GitHub Actions para os resultados da compilação Windows. A autenticação real A1/A3, a captura Windows e as consultas online precisam de homologação em ambiente Windows. Consulte [LEIA-ME.txt](LEIA-ME.txt) e [TESTES.txt](TESTES.txt).

## Dupla ancoragem e emissão

1. Habilite a opção **Ancoragem dupla**. São enviados apenas compromissos SHA-256 (e nonce para FreeTSA); os dados originais permanecem locais.
2. Encerre a coleta e abra **Central de sessões → Emitir agora (FreeTSA)**. Se o carimbo for conferido (hash, nonce, assinatura CMS, finalidade e cadeia do certificado fixado), selecione A1/A3. O PDF imediato é publicado antes de solicitar seus próprios comprovantes externos. A solicitação pode levar alguns segundos, sem depender de inclusão em bloco.
3. **Atualizar** consulta OpenTimestamps e ambas as fontes Bitcoin. Com seis confirmações e concordância das duas fontes, **Complementar Bitcoin** gera outro PDF assinado, com as provas disponíveis e os hashes dos PDFs anteriores. Nenhum PDF existente é sobrescrito. O comprovante do próprio PDF sempre fica separado na auditoria.
4. Dossiês antigos podem receber FreeTSA agora: o novo genTime não retroage à coleta. Provas anteriores permanecem válidas segundo seus próprios critérios.

O FreeTSA é um serviço externo gratuito não qualificado, sem SLA. A implementação valida com OpenSSL e usa impressões digitais DER fixadas da raiz e do certificado TSA publicadas pelo provedor, sem confiar automaticamente em certificados recebidos. A revogação não é consultada nesta versão; o PDF declara isso expressamente. Rotação de certificado exige atualização auditada do aplicativo. A confiança na origem dessas impressões digitais é a publicação oficial do provedor; não se trata de raiz ICP-Brasil nem de auditoria independente do relógio. A ancoragem mostra existência do compromisso até o horário indicado, não garante a autenticidade do conteúdo remoto.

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
