# Integração Minecraft da loja: fluxo de produção

O fluxo anterior, que iniciava um código na loja, é de testes. Em produção, o /vincular existente
no Minecraft/Discord é a origem do vínculo. A loja só abre a conta de cliente se o ID recebido
do Discord corresponder a um vínculo já confirmado pelo jogo. Não há instruções de vínculo no
checkout nem campo para digitar nick. O painel administrativo é separado.

O código local testa essa regra com LGZ_MINECRAFT_LOGIN_REQUIRED=True, mas ainda não a habilita
no perfil da VPS. Antes da ativação, localizar o código do bot e confirmar onde o /vincular
grava a relação entre o ID Discord e a identidade autenticada do jogador no servidor. O vínculo
deve vir da fonte confiável do bot/plugin, jamais de um identificador digitado na loja.
A remoção precisa invalidar a sessão e bloquear novas compras, sem trocar o destinatário de pedidos já feitos.

## Entrega a implementar com a integração real

- O pedido salva o UUID e o nick verificado ao ser criado; o UUID autenticado é o destinatário.
- Usar um identificador estável por item de pedido, com o produto e o destino registrados na compra.
- Criar a tarefa persistente após pagamento confirmado, separada de pagamentos de testes.
- A ponte do jogo verifica se a sessão do jogador está autenticada e online. Se não estiver,
  conserva a tarefa para processar quando ele entrar. Reconectar não cria uma segunda tarefa.
- A loja só marca entregue após a confirmação do jogo. O plugin precisa deduplicar o mesmo
  identificador de entrega mesmo após reiniciar; repetir só na loja não protege uma falha entre
  a concessão e a confirmação do jogo.
- Validar online, offline seguido de login, reinício, vínculo removido, repetição e estorno antes
  de habilitar compras reais. Não redirecionar automaticamente compra paga a uma conta recém-vinculada.
