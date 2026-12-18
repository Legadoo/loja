# Checkout real: preparação local, desligado na VPS

O código local contém criação de preferência do Checkout Pro, retorno para a página do pedido
e recebimento de Webhooks assinados. Nenhum deles confirma uma compra pelo redirecionamento do navegador.
O processo público atual continua bloqueando a configuração de vendas reais deliberadamente.

**Não ativar antes de validar a entrega Minecraft.** A decisão para o lançamento é esperar a integração
com o servidor. Nenhum pagamento, pedido de teste antigo ou confirmação de teste autoriza entrega.

- Integrar com o plugin de autenticação e a plataforma reais do Minecraft; validar o vínculo de uma sessão autenticada.
- Definir entrega por SKU no servidor correto e validar repetição sem entrega duplicada, indisponibilidade,
  reembolso e contestação. Guardar confirmação da entrega por item.
- Validar login público, persistência de segredos e reinício da VPS; conferir a conta Mercado Pago,
  não copiar credenciais para Git ou conversas.
- Configurar Webhooks de produção (evento Pagamentos) no Dashboard com o endereço público da rota
  e assinatura secreta. Usar o simulador da integração para verificar a recepção, sem cobrar.
- Validar ponta a ponta em homologação antes de criar um perfil explícito de publicação com checkout real.
  Não usar a chave de teste ou converter pedidos de teste em pedidos reais.
