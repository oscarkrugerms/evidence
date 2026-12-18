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
A linha atual de manutenção é a 2.5.x. Atualizações usam HTTPS no repositório oficial e SHA-256; o instalador ainda não possui assinatura Authenticode. O manifesto e o instalador são obtidos da mesma conta GitHub, sem assinatura independente. Proteja a conta mantenedora e não instale artefatos de forks.

Na 2.6.0, a CRL assinada da FreeTSA é consultada durante a emissão, verificada com raiz fixada e data da consulta; indisponibilidade é inconclusiva. Não implica consulta OCSP nem estado de revogação futuro. O verificador portátil OpenSSL verifica a assinatura CMS sem declarar confiança PKI; use o ITI para validação ICP-Brasil.

## Recursos web da 3.0.0

A captura remota exige autorização explícita. Não cole URLs privadas, tokens ou credenciais. O arquivo recebido é tratado como não confiável e preservado sem execução. HTML/WACZ são importados sem extração ou reprodução automática. O navegador Edge isolado usa perfil separado, mas não constitui isolamento de rede forense. Resultados criptográficos são condicionais à cobertura, formatos suportados e cadeia verificada. Testes locais não substituem auditoria externa ou homologação Windows com certificados reais.
