# Segurança

O Evidence lida com arquivos potencialmente sensíveis. Não envie dossiês, vídeos,
prints, certificados, chaves privadas ou dados pessoais em issues ou pull requests.

## Reporte responsável

Use o canal privado da aba Security do repositório, se habilitado. Se não estiver
disponível, solicite um canal privado ao mantenedor, sem publicar detalhes da
vulnerabilidade ou dados de clientes na solicitação. Evite divulgar uma falha
explorável antes de haver oportunidade de correção.

Informe versão, ambiente, impacto, passos de reprodução usando dados fictícios e,
se possível, uma proposta de correção.

## Escopo

O projeto verifica integridade em relação ao manifesto e aos compromissos.
OpenTimestamps e a assinatura digital não provam, isoladamente, que o conteúdo
exibido era verdadeiro nem que o ambiente de captura era inviolável.
A linha atual é 3.2.4 (candidata). Atualizações automáticas exigem manifesto Ed25519 autenticado por chave pública previamente confiável, além de SHA-256 e HTTPS no repositório oficial. A chave oficial ainda não está provisionada; instalação manual permanece disponível. O instalador não possui Authenticode. Não desative políticas de segurança do Windows; proteja a conta mantenedora e não instale artefatos de forks.

Na 2.6.0, a CRL assinada da FreeTSA é consultada durante a emissão, verificada com raiz fixada e data da consulta; indisponibilidade é inconclusiva. Não implica consulta OCSP nem estado de revogação futuro. O verificador portátil OpenSSL verifica a assinatura CMS sem declarar confiança PKI; use o ITI para validação ICP-Brasil.

## Recursos web da 3.0.0

A captura remota exige autorização explícita. Não cole URLs privadas, tokens ou credenciais. O arquivo recebido é tratado como não confiável e preservado sem execução. HTML/WACZ são importados sem extração ou reprodução automática. O navegador Edge/Chromium isolado usa perfil separado, mas não constitui isolamento de rede forense. Resultados criptográficos são condicionais à cobertura, formatos suportados e cadeia verificada. Testes locais não substituem auditoria externa ou homologação Windows com certificados reais.

## Atualizações autenticadas (3.1.1 em diante)

Manifesto SHA-256 pode ser assinado com Ed25519 (assinatura binária de 64 bytes).
A instalação automática exige assinatura válida e chave pública confiável provisionada
independentemente; não confie em chaves baixadas da mesma release. Até a configuração
da chave pelo mantenedor, a interface encaminha para instalação manual; nenhuma
assinatura Authenticode é presumida. A chave privada NÃO pertence ao GitHub ou ao
pacote. Exemplo offline com OpenSSL e Python, em diretório privado:

```sh
openssl genpkey -algorithm ED25519 -aes-256-cbc -out evidence-release.key
openssl pkey -in evidence-release.key -pubout -out evidence-release.pub.pem
python update_auth.py sign SHA256SUMS.txt SHA256SUMS.txt.sig evidence-release.key
python update_auth.py sign SHA256SUMS-linux.txt SHA256SUMS-linux.txt.sig evidence-release.key
python update_auth.py verify SHA256SUMS.txt SHA256SUMS.txt.sig evidence-release.pub.pem
```

Distribua a chave pública por canal independente e confira sua impressão digital.
Para homologação, configure a chave pública autenticada em
`%LOCALAPPDATA%/PDFTools/Evidence-update-trust/public.pem` (Windows) ou
`~/.local/share/evidence/state/update-public.pem` (Linux, respeitando XDG_DATA_HOME).
A chave oficial pode ser fixada em update_auth.py após decisão do mantenedor.
Não compartilhe a chave privada nem sua senha; mantenha backup offline.
O proxy HTTPS local fixa o IP público a cada túnel e bloqueia portas/protocolos
não admitidos. Não constitui sandbox completa de rede; não use URLs sensíveis.
