# Legendaryz Network • Etapa 1

Vitrine local e catálogo administrável com Django. Os cinco PDFs de referência permanecem na pasta LGZNETWORK. Os recortes de arte usados nesta prévia estão em `static/shop/images`; a interface usa HTML e CSS responsivos.

## Rodar no Windows

1. Abra `INICIAR_LOJA.cmd` e deixe a janela aberta.
2. Vitrine: http://127.0.0.1:8077/
3. Painel da equipe: http://127.0.0.1:8077/painel/. Gestores e superadministradores podem cadastrar, editar, publicar e retirar itens da vitrine, além de ajustar imagem, preços, destaque e servidor.
4. Admin nativo do Django: http://127.0.0.1:8077/admin/, reservado a superadministradores. Se ainda não tiver uma conta de superadministrador, use `CRIAR_ADMIN.cmd`. Digite a senha apenas no terminal.

A primeira execução cria o ambiente Python isolado se necessário, instala as dependências, roda as migrações e carrega as amostras sem sobrescrever alterações em produtos existentes. O banco usado nesta fase é SQLite para não tocar em nenhum banco PostgreSQL já configurado. O projeto prevê PostgreSQL via variáveis de ambiente para fases posteriores.

## Dar acesso a um gestor

1. Entre como superadministrador em http://127.0.0.1:8077/admin/.
2. Em **Usuários**, adicione ou abra a conta da pessoa.
3. Confirme que a conta está **Ativa** e adicione-a ao grupo **Gestores da Loja** em **Permissões → Grupos**. Não marque **Membro da equipe** ou **Superusuário** para esse perfil. Salve.
4. A pessoa entra em http://127.0.0.1:8077/painel/ com o próprio usuário e senha. Para revogar a permissão de gerente, remova-a do grupo. O painel não permite administrar usuários ou excluir produtos definitivamente.

Reinicie `INICIAR_LOJA.cmd` quando atualizar o projeto. Este login é para a equipe da loja e não conecta nenhuma conta externa.

## O que está liberado para teste

- Navegação Início, Loja, Comprar Cash, Suporte e Discord.
- Vitrine responsiva, filtros por servidor e categoria, busca, ordenação e detalhes.
- Carrinho demonstrativo no navegador, sem checkout.
- Catálogo editável e acesso administrativo separado.

Não use os preços ou produtos de exemplo como dados de produção. O login Discord precisa da configuração da Etapa 2. O vínculo Minecraft, pagamentos e entrega real ainda não estão habilitados. Não publique este servidor de desenvolvimento na internet.

## Testes

Com o ambiente criado, na pasta LOJA:

```powershell
.\.venv\Scripts\python.exe manage.py test
```

## Etapa 2: configurar login do Discord no Windows

1. No [Discord Developer Portal](https://discord.com/developers/applications), crie ou abra o aplicativo da Legendaryz Network. Na aba **OAuth2**, em **Redirects**, adicione exatamente `http://127.0.0.1:8077/conta/discord/retorno/` e salve. Mantenha a barra final. A configuração local depende de o portal aceitar esse retorno e de o teste real funcionar.
2. Anote o **Client ID** e tenha o **Client Secret** desse aplicativo à mão. Se já existir um segredo em uso, não o redefina sem confirmar o impacto. No Discord, ative **Configurações → Avançado → Modo desenvolvedor**, clique com o botão direito em seu servidor e escolha **Copiar ID do servidor**.
3. Na pasta LOJA, execute `CONFIGURAR_DISCORD.cmd`. Informe os IDs e, se quiser mostrar um botão de entrada a quem não é membro, informe o convite oficial. Cole o Client Secret **somente no prompt local com entrada oculta**. Esse assistente guarda a configuração na área local do Windows, fora do projeto e do OneDrive. Não envie o segredo no chat, não edite o `.env.example` com o valor e não use token de bot.
4. Abra a loja e faça o teste pelo endereço `http://127.0.0.1:8077/conta/` **no mesmo PC**, não por `localhost` nem pelo IP da rede. Confirme no Discord as permissões de identificação e participação. Teste com uma conta membro e outra que não participa. O botão **Reverificar Discord** inicia uma nova verificação. Não é preciso instalar bot nesta etapa.
5. Para um deploy futuro, cadastre o callback HTTPS real e configure `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET`, `DISCORD_GUILD_ID`, `DISCORD_REDIRECT_URI` e, opcionalmente, `DISCORD_INVITE_URL` como segredos/variáveis do servidor. A configuração local não é usada quando DEBUG está desligado.

O painel da equipe usa um login diferente. O login de cliente armazena ID, nome, avatar do Discord e última confirmação no servidor; não armazena e-mail, senha, access token ou refresh token. Não há checkout ou compras reais nesta fase.

No computador, o configurador aceita Enter no campo Client Secret para o teste com PKCE S256. O modo sem segredo fica restrito ao endereço local da LOJA. Para produção, use o Client Secret e HTTPS.

## Conta, compras e remoção de emergência

- Em **Minha conta → Dados e segurança**, o cliente pode salvar ou limpar um e-mail opcional de contato. Não há confirmação ou envio de e-mail, e o endereço não altera o login. O cliente troca a senha nas configurações do próprio Discord. A equipe pode mudar sua senha local pelo menu **Minha senha**.
- Em **Minha conta → Minhas compras**, o cliente vê apenas os seus pedidos. O checkout ainda não está conectado, por isso não há pedidos reais nesta versão.
- Em **Painel da equipe → Vínculos**, gestores autorizados podem remover apenas o vínculo Minecraft específico após confirmar e registrar o motivo. A ação invalida códigos pendentes e mantém a conta Discord e os pedidos. A lista mostra um histórico das remoções.
- A ponte com o servidor de jogo continua adiada. A remoção não altera o apelido do jogador, não realiza reembolsos e não ativa entregas.
