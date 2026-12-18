# PDFTools Evidence

[![Testes](https://github.com/oscarkrugerms/evidence/actions/workflows/ci.yml/badge.svg)](https://github.com/oscarkrugerms/evidence/actions/workflows/ci.yml) [![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue)](LICENSE)

Aplicativo local para aquisição, preservação e documentação de evidências digitais no Windows 11.

**Versão atual:** 2.2.1 — em homologação no Windows.

## Recursos

- Sessões com capturas de tela, vídeo contínuo ou ambas, com barra flutuante e atalhos de teclado.
- Registro encadeado de eventos, inventário SHA-256 e preservação dos arquivos originais.
- Conferência horária NTP, ancoragem OpenTimestamps e verificação cruzada de provas com duas fontes públicas Bitcoin.
- Relatório PDF com anexos internos e assinatura digital CMS por certificado disponível no repositório do Windows.
- Emissão definitiva em duas etapas, recuperação de sessões e verificação independente.

O programa não instala serviço residente, não exige assinatura mensal e não envia os arquivos de evidência aos servidores de ancoragem. O serviço público gratuito não possui SLA; a confirmação depende de terceiros e da blockchain. A verificação por APIs públicas não equivale à validação da rede por nó Bitcoin próprio. A assinatura digital e a ancoragem não autenticam, isoladamente, a origem do conteúdo exibido.

## Instalação

Python 3.12 no Windows 11. FFmpeg/FFprobe são usados para vídeo.

Extraia o pacote de distribuição em uma pasta temporária, feche a versão anterior e execute:

```bash
python install_evidence.py
```

O instalador mantém um backup técnico e utiliza o ambiente virtual exclusivo de `%LOCALAPPDATA%/PDFTools/Evidence`. Não modifica dossiês nem outras ferramentas PDFTools.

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

A versão 2.2.1 corrige a codificação UTF-8 dos testes e dos subprocessos OTS no Windows. Consulte TESTES.txt para os resultados locais. A autenticação real A1/A3, a captura Windows e as consultas online precisam de homologação em ambiente Windows. Consulte [LEIA-ME.txt](LEIA-ME.txt) e [TESTES.txt](TESTES.txt).

## Segurança e contribuição

Nunca inclua dossiês de clientes, capturas reais, vídeos, certificados, chaves privadas ou preferências locais no Git. Utilize somente dados fictícios em testes. O arquivo `.gitignore` é uma camada adicional, não substitui a revisão de todos os arquivos antes de publicar.

O código próprio do Evidence é disponibilizado gratuitamente sob a [licença MIT](LICENSE), inclusive para uso comercial, modificação e redistribuição, preservados os avisos da licença. As dependências externas conservam suas próprias licenças. Nenhuma assinatura mensal é exigida pelo Evidence.

Consulte [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) e [CHANGELOG.md](CHANGELOG.md). Disponibilize apenas dados fictícios em contribuições e relatos públicos.

## Referências

- [OpenTimestamps](https://opentimestamps.org/)
- [Cliente oficial OTS](https://github.com/opentimestamps/opentimestamps-client)
- [Esplora API](https://github.com/Blockstream/esplora/blob/master/API.md)
- [Mempool API](https://mempool.space/docs/api/rest)
- [FFmpeg](https://ffmpeg.org/documentation.html)
