# Dependências de terceiros

O código próprio do Evidence segue MIT. Os componentes externos mantêm suas licenças.
A distribuição do instalador inclui CPython e os pacotes Python instalados no
runtime; os avisos de licença originais e metadados dos pacotes são preservados.
As bibliotecas Qt/PySide são carregadas dinamicamente e podem ser substituídas
por versões compatíveis. Consulte as licenças e os códigos-fonte correspondentes
nos projetos abaixo; a lista exata das versões empacotadas é registrada durante
a compilação.

- CPython: https://www.python.org/downloads/source/ e https://github.com/python/cpython
- Qt for Python / PySide6: https://wiki.qt.io/Qt_for_Python e https://download.qt.io/official_releases/QtForPython/
- Qt: https://download.qt.io/official_releases/qt/
- Pillow: https://github.com/python-pillow/Pillow
- ReportLab: https://pypi.org/project/reportlab/
- pypdf: https://github.com/py-pdf/pypdf
- OpenTimestamps: https://github.com/opentimestamps/opentimestamps-client e https://github.com/opentimestamps/python-opentimestamps
- Dependências transitivas: veja os metadados e LICENÇAS em runtime/Lib/site-packages e o inventário Python gerado pelo build.

FFmpeg/FFprobe não são distribuídos no instalador: obtenha-os separadamente
em https://ffmpeg.org/download.html. Consulte a licença de sua distribuição.

OpenSSL CLI 3.x é usado externamente (não redistribuído pelo Evidence): https://www.openssl.org/ ou https://gitforwindows.org/.
FreeTSA é serviço externo gratuito, não qualificado: https://www.freetsa.org/freetsa.html.

- Cryptography: https://github.com/pyca/cryptography
- Playwright Python e seu driver: https://github.com/microsoft/playwright-python e https://github.com/microsoft/playwright
- Microsoft Edge não é redistribuído: usa o navegador já instalado no Windows.
- SingleFile e Webrecorder são ferramentas externas opcionais; o Evidence importa seus arquivos sem executar o conteúdo. Links: https://github.com/gildas-lormeau/SingleFile e https://webrecorder.net/.

pypdfium2 (Apache-2.0 ou BSD-3-Clause) e PDFium (BSD e avisos de terceiros). Ver licenças incluídas na distribuição Python e https://github.com/pypdfium2-team/pypdfium2 .
