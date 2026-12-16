# Etapa 3: vínculo Minecraft sem alterar apelidos

A loja emite o código em `/conta/minecraft/` para um cliente com Discord vinculado e participação no servidor confirmada recentemente. Cada código expira em 10 minutos; outro código invalida o anterior e o mesmo código nunca confirma duas contas. O banco guarda a impressão do código, o UUID e o nick recebidos do servidor.

## Integração no servidor

- Implemente `/vincular CÓDIGO` no servidor/ponte que pode confirmar a autenticação do jogador. Use a API do plugin de login já existente. Se a autenticação estiver pendente ou não puder ser confirmada, não envie nada para a loja.
- Capture o UUID e o nick da sessão **no próprio servidor**, não aceite esses dois valores como argumentos do comando e não envie senhas. O código precisa aparecer somente para o jogador; não registre código, chave, senha ou token nos logs.
- Somente a ponte autorizada recebe a variavel `MINECRAFT_LINK_KEY`, uma chave exclusiva e aleatória de ao menos 43 caracteres URL-safe. Configure a mesma chave na loja. Não use um token de Discord ou a senha de um jogador.
- Servidor de jogo remoto precisa de uma URL HTTPS da loja acessível ao servidor. Não exponha o Django de desenvolvimento na internet. HTTP só é aceito em teste local pelo endereço de loopback, e o UUID/nick precisam vir da sessão de jogo verificada.
- Se você tem modos diferentes no mesmo network, escolha um ponto de autenticação que consiga afirmar a identidade do jogador em todos eles. Não compare UUIDs offline diferentes como se fossem o mesmo jogador e não entregue pelo apelido visual.

### Contrato da ponte

```
POST /conta/minecraft/confirmar/
Content-Type: application/json
Authorization: Bearer <chave exclusiva da ponte>

{"code":"ABCDE-FGHJK","player_uuid":"123e4567-e89b-42d3-a456-426614174000","nickname":"JogadorTeste"}
```

O exemplo tem dados fictícios. Uma resposta `200 {"ok":true}` confirma o vínculo. Um código inválido, usado ou expirado retorna `404`. A nova tentativa de atribuir um nick ou UUID já vinculado a outra conta retorna `409`. Um Discord desatualizado retorna `403` com orientação para reverificar; a autenticação da ponte inválida retorna `401`. Não tente fazer vinculação por conta própria se a integração retornar erro. Na confirmação, mostre apenas o resultado ao jogador e peça que confira Minha conta na loja.

Fora do escopo atual: alterar nome, sincronizar apelido no Discord, cobrar, comprar, entregar item ou transferir um vínculo pelo frontend.
