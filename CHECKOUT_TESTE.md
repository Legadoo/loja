# Checkout de teste | Legendaryz Network

## Simulação local (padrão)
Abra http://127.0.0.1:8077/loja/, adicione um produto, abra o carrinho e escolha **Revisar pedido de teste**. Entre ou reverifique seu Discord caso solicitado. Depois de criar o pedido, use **Simular aprovação** ou **Simular recusa** no detalhe. O histórico marca esses pedidos como teste. Não há cobrança, cartão, Pix ou entrega no Minecraft.

## Teste no Mercado Pago (opcional, ainda não validado com uma conta)
1. Use uma aplicação **própria da Legendaryz** no [Mercado Pago Developers](https://www.mercadopago.com.br/developers/pt/docs/checkout-pro-preferences/test-accounts). Em **Credenciais de teste**, localize o Access Token e o ID da conta de teste **vendedora** do Brasil. Não reutilize a aplicação de outro projeto nem use as credenciais de produção.
2. Feche apenas o servidor local da loja. Abra um PowerShell na pasta LOJA e defina as variáveis abaixo. A leitura protegida não imprime o token nem o deixa escrito no comando. Não cole o token no chat, em capturas de tela ou em arquivos do projeto.
   
   ```powershell
   $env:LGZ_MP_TEST_SELLER_ID = Read-Host 'ID da conta vendedora de teste'
   $env:LGZ_MP_TEST_ACCESS_TOKEN = (Read-Host 'Access Token de teste' -AsSecureString | ForEach-Object { [System.Net.NetworkCredential]::new('', $_).Password })
   $env:LGZ_MP_TEST_ENABLED = '1'
   .\INICIAR_LOJA.cmd
   ```
3. Gere um pedido **novo**, prepare a preferência e abra o endereço exibido usando somente a conta compradora e os dados de teste. A [documentação de compras de teste](https://www.mercadopago.com.br/developers/pt/docs/checkout-pro-preferences/integration-test/test-purchases) orienta a usar uma janela anônima. Sem credenciais aceitas da conta vendedora de teste, a loja não gera o endereço de pagamento.
4. Retorne ao pedido e use **Consultar pagamento**. O aplicativo só aceita resposta da API que bata com vendedor, referência, total em BRL e que esteja marcada como teste. Só um pagamento aprovado e creditado muda o status. Nenhum endereço externo de notificação é necessário para essa conferência manual.
5. Saia da loja e feche a janela do PowerShell ao terminar; as variáveis dessa sessão são descartadas. Para voltar ao simulador em uma sessão nova, inicie normalmente com INICIAR_LOJA.cmd.

O checkout desta etapa só existe no endereço local exato e com DEBUG habilitado. A fase de produção precisará de revisão separada, conta da loja, HTTPS, notificações verificadas e regras claras para reembolsos, conciliação e entrega. Não há configuração nem rota de produção neste código.


## Pagamento feito não apareceu no pedido
Não pague novamente. Na tela do pedido, use **Consultar pagamento**. Se ainda estiver pendente, abra **Já pagou e o pedido não atualizou?** e informe o ID numérico da operação que aparece no comprovante de teste. A loja confere a operação pelo ID e só atualiza se os dados do vendedor, valor em BRL, referência ou preferência e status de teste estiverem corretos.

O mesmo recurso está em **Painel da equipe → Pedidos**. O painel é somente para gestores autorizados, não oferece marcação manual de pagamento e não entrega itens.
