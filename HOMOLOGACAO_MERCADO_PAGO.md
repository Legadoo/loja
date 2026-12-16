# Homologação do Checkout Pro com Orders

O pedido antigo de Mercado Pago (com Preferências) continua preservado, pendente e sem entrega. Não o repague.

1. Na pasta LOJA abra PowerShell e execute `.\INICIAR_HOMOLOGACAO.ps1`. Use o User ID da conta vendedora de teste e a credencial da aplicação de teste vinculada a essa conta. O token é digitado em modo oculto e descartado da sessão quando o programa sai. A loja não abre se a API não autenticar a conta vendedora como teste; não use a conta pessoal para contornar essa barreira.
2. Acesse `http://127.0.0.1:8077/loja/` e crie **um novo pedido de teste** com um item do catálogo, usando o login Discord da loja. No pedido, escolha **Preparar checkout de homologação**.
3. Abra o link em uma janela anônima, sem login numa conta pessoal do Mercado Pago, e use apenas o [cartão de teste e os cenários documentados](https://www.mercadopago.com.br/developers/pt/docs/checkout-pro-orders/integration-test/test-purchase-with-card?scope=prod). Use um pedido separado para cada cenário de aprovação ou recusa.
4. Volte ao pedido e clique em **Consultar homologação**. Na aprovação, verifique **Pago** e **Ainda não entregue**, tanto em Minhas compras quanto no painel da equipe. Na recusa terminal, verifique **Cancelado** e **Ainda não entregue**. Enquanto a API examina o pagamento, ele fica pendente. Nunca use cartão real.

O checkout só é acessível na loja local, rejeita IDs fora do padrão ORDTST e valida vendedor de teste, referência, total, moeda e status no endpoint oficial. O banco impede que esse pedido avance para entrega. Produção, webhook público e Minecraft não são parte desta homologação.
