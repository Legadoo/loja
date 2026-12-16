# VPS Windows: Git, PostgreSQL e Caddy

## 1. Versione primeiro no PC
Este repositório guarda código, artes e catálogo inicial. Nunca versiona banco, clientes, pedidos, logs, uploads ou credenciais. Publique como **privado**. Não faça upload da pasta LOJA inteira pelo navegador. Caso use GitHub Desktop, escolha **Add local repository**, selecione LOJA, depois **Publish repository** com **Keep this code private** marcado.

## 2. Os únicos instaladores de sistema que faltam na VPS
Use as versões compatíveis com seu Windows Server, de fonte oficial:
- [Git for Windows](https://git-scm.com/install/windows), para clonar o repositório.
- [Python 3.13 para Windows](https://www.python.org/downloads/windows/), instalador x64, com launcher/PATH habilitados.
- [PostgreSQL para Windows](https://www.postgresql.org/download/windows/), série 17 se a VPS usa Windows Server 2019/2022. Instale o servidor e as ferramentas de linha de comando; não é necessário Stack Builder para esta loja. Mantenha o banco acessível só localmente e a senha fora do Git/chat. Separe o usuário e o banco da loja.

O **Caddy já instalado fica onde está**. Django e Waitress serão instalados dentro de .venv da Legendaryz, nunca como instalação global. Para clonar um repositório privado, prefira uma chave de deploy **somente leitura** vinculada só a esse repositório, ou autenticação do Git aprovada na VPS. Não coloque um token no endereço do repositório.

## 3. Clone e prepare
Clone em pasta exclusiva, por exemplo C:\Sites\LegendaryzLoja. Depois, dentro dela:
```powershell
.\PREPARAR_DEPENDENCIAS_VPS.cmd
```
Isso prepara apenas o ambiente Python local da loja. Não inicia servidor, não toca no banco nem no Caddy. Se quiser ver a vitrine antes de configurar PostgreSQL e domínio, abra `ABRIR_PREVIA_VPS.cmd`; a prévia só funciona no navegador da VPS e usa um SQLite próprio.

## 4. Antes de publicar
Confirme o domínio, o banco vazio e a porta interna livre. Use o perfil `config.settings_public` e a sequência em PUBLICACAO.md. Importe `catalogo-inicial.json` só no banco novo e revise os produtos e preços. Configure o Waitress no loopback, em uma porta diferente da de qualquer site existente. `Caddyfile.legendaryz.example` é um bloco de referência para integrar ao arquivo atual; não é para substituir o Caddyfile existente. Valide e mantenha uma cópia do original antes de recarregar.

Ainda não há autorização para habilitar cobrança ou entrega. A vistoria final do domínio, HTTPS, PostgreSQL, painel, Discord e arquivos acontece na própria VPS.
