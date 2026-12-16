# Separação de pagamentos e entrega

A LOJA continua em desenvolvimento. Não existe rota pública para pagamento real, webhook de produção, nem entrega automática. A operação de teste anterior continua como pendente. Não converta pedidos antigos para produção.

- `local_test` e `mp_test` podem apresentar um pagamento simulado, mas não podem mudar para entrega em processamento ou entregue, inclusive no banco.
- Uma futura confirmação usa o serviço interno `shop.mercado_pago_live.confirm_payment`. Ele só aceita pedidos novos `mp_live` ligados a uma preferência real, consulta a conta autenticada, o pagamento e o pedido comercial no Mercado Pago e recusa divergências ou duplicação. A confirmação nunca dispara entrega.
- O serviço permanece desligado. Só pode funcionar fora de DEBUG, com um interruptor explícito de lançamento, conta vendedora real autenticada e diferente da identificada para teste, e sem modo de teste ligado no mesmo processo. Não use credenciais de teste em produção nem guarde tokens neste repositório.

Antes da ativação: configurar conta da loja e servidor HTTPS, criar o checkout real com preferência vinculada ao pedido no backend e validar o webhook assinado. Testar ponta a ponta em homologação, incluindo estorno/contestação antes de entrega e idempotência. A integração com Minecraft deve ser feita e testada separadamente, quando o servidor estiver acessível.

Referências: [Obter pagamento](https://www.mercadopago.com.br/developers/pt/reference/online-payments/checkout-pro-preferences/get-payment/get) e [Obter pedido comercial](https://www.mercadopago.com.br/developers/pt/reference/online-payments/checkout-pro-preferences/merchant-orders/get-merchant-order/get).
