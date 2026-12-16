# Publicação da vitrine Legendaryz
A preparação está feita no projeto. Nenhum domínio, DNS, hospedagem ou ambiente público foi alterado. A homologação externa do Mercado Pago está adiada; não considere vendas liberadas.

## Local e público são ambientes separados
- `INICIAR_LOJA.cmd` continua para desenvolvimento. Não exponha o `runserver`, SQLite, PowerShell, OneDrive, segredos ou a porta de desenvolvimento.
- No servidor de destino, use o perfil `config.settings_public`, em servidor WSGI de produção atrás de HTTPS. Limite acesso direto ao proxy e, somente se o proxy remover/redefinir cabeçalhos recebidos do cliente, configure `DJANGO_TRUST_TLS_PROXY=1`. Não confie no cabeçalho enviado diretamente pela internet.
- Configure nas variáveis do serviço: `DJANGO_DEBUG=0`, `DJANGO_PUBLIC_HOST` (apenas o hostname público), `DJANGO_SECRET_KEY` nova e exclusiva, `PGHOST`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` e, se necessário, `PGPORT`. PostgreSQL remoto exige TLS com verificação do servidor, incluindo CA apropriada. Veja `requirements-postgres.txt`.
- Não copie `db.sqlite3`, `.env.local-key`, amostras, backups ou credenciais locais para o servidor. Comece com um banco próprio, revise produtos, imagens e preços antes de publicar. Importe só dados aprovados.
- Se quiser login público com Discord, configure o callback `https://DOMINIO/conta/discord/retorno/` no app autorizado e no servidor. A configuração de loopback não será reaproveitada. Nunca cole o segredo no chat.
- Pagamentos e Minecraft ficam desligados nesta fase. Não configure tokens ou chaves dessas integrações neste perfil.

## Pré-checagem e validação no destino
1. Rode `python manage.py verificar_publicacao --settings=config.settings` com as variáveis planejadas. O comando lista problemas sem conectar ao banco nem publicar nada.
2. No servidor preparado: `python manage.py check --deploy --settings=config.settings_public`. Configure um backup e teste a restauração antes de executar `migrate`. Depois rode `collectstatic --noinput --settings=config.settings_public` e configure o proxy para servir `/static/` e apenas os uploads públicos do catálogo de `/media/`; nunca sirva a pasta do projeto inteira nem execute arquivos em `/media/`.
3. Valide uma prévia no domínio escolhido (desktop/celular, imagens, links, HTTPS e cookies, painel com gestor e superadmin, checkout indisponível, Discord se configurado). Verifique logs sem tokens, acesso restrito a backups e persistência dos uploads.
4. A divulgação da URL e a ativação de pagamentos ficam para decisões separadas. Antes de vendas, conclua homologação e validação do checkout real, webhook de produção e controles de entrega.

[Checklist oficial do Django](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/).
