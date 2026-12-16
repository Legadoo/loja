# Vitrine oficial e Discord

A abertura padrão de INICIAR_LOJA.cmd mostra a vitrine sem modo de teste. O carrinho guarda itens no navegador, mas o checkout não aceita pedidos. Os pedidos antigos de teste estão preservados no painel interno; não aparecem em Minhas compras na vitrine.

- /discord/ usa o widget público oficial do servidor para consultar a quantidade online, atualizada enquanto a página estiver visível. Sem lista nominal de membros, sem acesso às conversas e sem bot.
- Para habilitar o convite público e o total aproximado de membros, configure DISCORD_INVITE_URL no ambiente ou no configurador do Discord. Use um convite permanente do servidor Legendaryz; a loja valida o ID do servidor com a API antes de exibir ou contar membros do convite. Enquanto não houver convite válido, o botão abre o servidor para quem já é membro e o total fica oculto.
- Anúncios, Eventos e Comunidade apresentam as áreas da comunidade conforme o PDF. Eles não replicam mensagens privadas.
- Para colocar o link da loja no Discord, primeiro publique a vitrine e confirme a URL HTTPS definitiva. Um endereço 127.0.0.1 não é acessível pelos membros. Use um link no canal aprovado ou no perfil do servidor, sem divulgar dados de configuração.
- Se precisar voltar ao simulador local, execute em um PowerShell separado: `$env:LGZ_STORE_LOCAL_SIMULATOR='1'; .\INICIAR_LOJA.cmd`. O checkout de homologação continua usando INICIAR_HOMOLOGACAO.ps1 quando necessário. Nada disso habilita vendas ou entregas na vitrine pública.
