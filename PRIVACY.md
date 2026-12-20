# Privacidade / Privacy

O Evidence não exige cadastro e não executa serviço residente. Os dados capturados e os dossiês ficam na pasta indicada pelo operador. O armazenamento não é criptografado automaticamente; controle acesso e backups conforme a sensibilidade do caso.

- FreeTSA RFC 3161: somente compromisso criptográfico e nonce; consultas de certificados/CRL/OCSP solicitam dados públicos do prestador, que pode observar endereço IP e horários.
- Bitcoin opcional: compromissos criptográficos e consultas a fontes públicas; sem envio automático de capturas.
- Captura remota: envia URL pública à FreeTSA **somente mediante confirmação explícita**. O provedor pode conhecer URL, IP e horário; nunca use links privados, tokens ou segredos. A captura Edge/Chromium e o HEAD contatam o próprio site e seus recursos externos. Importar HTML/WACZ não executa conteúdo ou envia arquivos.
- NTP: consultas a fontes públicas.
- Atualização: consulta GitHub e baixa instalador oficial após ação autorizada.
- Assinatura: utiliza certificado disponível no Windows (A1/A3) ou PFX/P12 no Linux (A1); a validação da cadeia pode consultar provedores de revogação. As chaves privadas não são exportadas.
- O verificador local não envia documentos aos serviços acima. Links externos e consulta Bitcoin são opcionais.
- O usuário deve revisar conteúdo, dados pessoais e segredos antes de qualquer compartilhamento. Não publique dossiês, certificados, senhas ou logs identificáveis em issues/PRs.

Evidence does not require an account or run a background service. Originals remain in the chosen folder. Remote web capture sends a public URL only after explicit confirmation; a local browser/HEAD contacts the destination and its resources. Timestamp and optional blockchain operations send commitments and public certificate requests, not screenshots. The program does not automatically encrypt stored dossiers. Protect client data and never upload private evidence to a public issue tracker.
