# Como contribuir

1. Abra uma issue com descrição e reprodução em ambiente de teste.
2. Use uma branch própria, com alterações limitadas ao objetivo.
3. Instale as dependências indicadas no README e execute:
   `python -m unittest discover -s tests -v`.
4. Verifique a manutenção dos originais, compatibilidade dos dossiês, relatórios e
   assinaturas. Nunca altere um dossiê existente para fazê-lo passar na verificação.
5. Abra uma pull request, explicando o que mudou e como testou.

Use apenas arquivos gerados sinteticamente. Não publique dados pessoais ou
documentos de clientes. Não inclua certificados, ambientes virtuais nem evidências.
Testes automatizados não substituem a validação real do Windows, do certificado
digital e dos serviços externos.
