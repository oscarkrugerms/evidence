# Evidence — metodologia e modelo de confiança

## Aquisição

O Evidence registra a aquisição por captura direta da tela, vídeo sem áudio, captura pública remota FreeTSA ou navegador Edge/Chromium/Chromium isolado local. A captura remota é registro produzido pelo servidor externo, não prova absoluta de autoria ou veracidade. A representação capturada pode diferir segundo localização, cookies, bloqueios, viewport, carregamento dinâmico ou momento de acesso. O Evidence preserva o PDF remoto sem alteração e registra o URL solicitado.

HTML/WACZ importados são preservados byte a byte, sem abrir ou executar o conteúdo. O WACZ recebe validação estrutural básica (nomes seguros, datapackage e archive); não equivale à validação completa WACZ, assinaturas, replay ou autenticação da coleta original. SingleFile e Webrecorder são usados externamente, não controlados pelo Evidence.

A requisição HEAD opcional registra status e cabeçalhos selecionados, redirecionamento anunciado e certificado TLS apresentado na conexão autenticada; ela não replica a resposta da FreeTSA. A captura Edge/Chromium local registra URL final e cadeia de redirecionamentos da navegação principal. O navegador é isolado do perfil habitual, mas não é ambiente forense inviolável nem isolamento de rede completo. A captura integral tem limites de dimensões e não força a materialização de todo conteúdo virtualizado.

## Integridade e temporalidade

Cada evento referencia SHA-256 do evento anterior e, se aplicável, o arquivo adquirido. O manifesto lista hashes dos originais e do diário. Início, capturas (com intervalo mínimo de 30 s), marcos periódicos de cinco minutos durante sessão ativa e fim recebem compromissos separados quando FreeTSA foi habilitada; durante diálogos modais ou operações demoradas, um marco pode atrasar. O comprovante de cada compromisso é verificado novamente na emissão. Mudanças de época monotônica e diferenças entre UTC local e monotônico superiores a 2 s são sinalizadas, não corrigidas automaticamente. O relógio local não é uma autoridade temporal. A política FreeTSA impõe limite de uma requisição de timestamp por segundo por IP.

Na emissão, RFC 3161 é conferido por OpenSSL: digest, nonce, assinatura, cadeia e certificado fixado. CRL assinada e OCSP assinado são consultados quando disponíveis; a ausência é declarada. A confirmação revogação é relativa à janela documentada, não uma afirmação permanente. Uma revogação confirmada impede a emissão. Bitcoin permanece facultativo e sua conferência usa as fontes já existentes.

O PDF assinado referencia o ZIP exclusivo por tamanho e SHA-256 e incorpora manifesto, diário, compromissos, comprovantes e originais selecionados dentro dos limites. A cópia principal do MP4 corresponde ao hash no manifesto, sem substituir os MKV. O relatório PDF remoto preservado, certificados e registros de verificação podem ser incorporados ao PDF assinado; excedentes permanecem no pacote. A verificação de assinatura remota é conservadora: somente formatos CMS detached e RFC3161 reconhecidos, cobertura integral, confiança na raiz publicada e certificados fixados são reportados; um CMS signingTime não equivale a carimbo RFC3161. O verificador não atesta conformance PAdES do PDF externo.

## PAdES-LT/LTA — estudo e próximo passo

O PDF usa CMS detached com atributo ESS e ByteRange. O carimbo RFC3161 separado e os comprovantes incorporados não constituem, só por isso, conformidade PAdES-B-T, B-LT ou B-LTA. Para LT/LTA é necessário implementar e testar carimbos de assinatura e documento, DSS/VRI, material de revogação e validação das revisões incrementais, inclusive cadeia ICP-Brasil, políticas e interoperabilidade com verificadores independentes. Essa etapa exige biblioteca de assinatura PDF madura, fixtures e teste real A1/A3. O Evidence 3.0.0 não reivindica esses perfis.

## Ameaças e limitações

Hashes não garantem autoria, conteúdo verdadeiro ou inexistência de alteração anterior ao primeiro compromisso externo. Um computador controlado pelo operador ou malware pode adulterar o conteúdo antes da aquisição. O modelo preserva registros e reduz a janela de reconstrução graças às referências temporais independentes. Não há auditoria externa certificada. Não há promessa de aceitação automática por tribunais. Verifique o PDF assinado no original digital, não na impressão.

## Referências técnicas

- https://www.rfc-editor.org/rfc/rfc3161
- https://www.freetsa.org/freetsa.html
- https://freetsa.org/index_en.php#tap-url-2
- https://docs.openssl.org/3.5/man1/openssl-ocsp/
- https://opentimestamps.org/
- https://github.com/gildas-lormeau/SingleFile
- https://webrecorder.net/
- https://specs.webrecorder.net/wacz/1.1.1/
- https://validar.iti.gov.br/
