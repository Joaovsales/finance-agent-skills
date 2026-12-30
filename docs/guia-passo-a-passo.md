# Seu primeiro agente financeiro com Securo

O Securo sincroniza contas bancárias e mostra os dados em um painel no seu servidor. O servidor MCP, que já faz parte do [projeto original](https://github.com/securo-finance/securo), permite que um agente consulte esses dados usando ferramentas como a lista de contas e o resumo mensal.

## 1. Separe o que você vai usar

- Um VPS com Ubuntu 24.04 LTS e acesso SSH com `sudo`. No vídeo, o João usa Hostinger, sem parceria. Você pode usar qualquer VPS que rode Docker Compose.
- O Securo. Neste guia, use o [fork do João nesta revisão][fork]. Ele inclui a configuração do Docker para restringir as portas à VPN e usar uma conta de banco de dados com permissões de leitura no MCP.
- Uma [conta no Pluggy](https://dashboard.pluggy.ai) para sincronizar bancos no Brasil. Você pode testar o Securo com lançamentos fictícios antes de conectar um banco.
- Uma rede privada entre o VPS e seu computador. Os comandos do guia usam Bash no VPS e no computador.

Use o console do provedor para recuperar o acesso se mudar a configuração de SSH. Mantenha as portas do Securo fechadas no firewall público do VPS desde o início.

## 2. Conecte o VPS e seu computador por uma rede privada

No VPS, instale os utilitários e siga a [instalação oficial do Tailscale](https://tailscale.com/docs/install/linux).

```bash
sudo apt update
sudo apt install -y ca-certificates curl git openssl python3
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
tailscale ip -4
```

Abra o link que `tailscale up` mostra e autorize o VPS. Anote o endereço que `tailscale ip -4` imprime. Instale o [Tailscale no seu computador](https://tailscale.com/download) e entre na mesma rede. Para este guia, use uma rede só com seus dispositivos de confiança. Se a rede for compartilhada, [restrinja o acesso](https://tailscale.com/docs/features/access-control) às portas TCP 3000 e 8765 do VPS aos seus dispositivos e remova as permissões mais amplas que também dão acesso a essas portas.

No computador, rode o teste abaixo em Bash. Quando o terminal pedir, cole o endereço que o VPS mostrou.

```bash
read -r -p 'IPv4 do VPS no Tailscale: ' SECURO_IP
tailscale ping "$SECURO_IP"
```

Um `pong` confirma que o computador alcança o VPS pela rede privada. Use essa rede para acessar o Securo. Nunca publique as portas em todas as interfaces do host. Mantenha as portas 3000, 8000 e 8765 fechadas no firewall público, sem encaminhamento de portas ou Tailscale Funnel.

## 3. Instale o Securo com Docker Compose

No VPS, configure o repositório do Docker para Ubuntu e instale o Compose. Estes comandos são da [documentação do Docker para Ubuntu](https://docs.docker.com/engine/install/ubuntu/#install-using-the-apt-repository).

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF_DOCKER
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF_DOCKER
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo docker compose version
```

O `docker compose version` deve mostrar a versão 2.24.4 ou posterior, exigida pela [configuração do fork][compose]. Em um VPS novo, siga os comandos de instalação do [fork][fork]. Use uma pasta nova. A sessão iniciada por `sudo -i` executa os comandos seguintes como administrador do VPS.

```bash
sudo -i
git clone https://github.com/Joaovsales/securo.git /opt/securo
cd /opt/securo
git checkout --detach 7d194808ddd552a87dd8e1d3
deploy/init-env.sh
deploy/check-selfhost.sh
docker compose up -d --build
docker compose ps -a
docker compose port frontend 8080
docker compose port backend 8000
docker compose port mcp-server 8765
```

O script cria o `.env` com permissão `600`, gera as chaves e usa o IPv4 do Tailscale. Mantenha o arquivo no servidor e preserve a chave `SECRET_KEY`, que o Securo usa para abrir credenciais salvas. O endereço público do VPS não deve aparecer nas três verificações de porta. A interface web e o MCP devem mostrar o IPv4 do Tailscale, enquanto a API na porta 8000 deve mostrar `127.0.0.1`.

No computador, use o endereço que você guardou no passo 2. O comando abaixo deve retornar `{"has_users":false}` em uma instalação nova. Abra no navegador a URL que ele imprime e crie o primeiro administrador. Selecione BRL e Português (Brasil). Depois do login, confirme que aparece a carteira inicial.

```bash
curl -fsS "http://$SECURO_IP:3000/api/setup/status"
printf '\nhttp://%s:3000/setup\n' "$SECURO_IP"
```

## 4. Conecte seus bancos pelo Pluggy

1. No painel do Pluggy, vá para **Applications**, crie um aplicativo e guarde o **Client ID** e o **Client Secret**. Confira se o aplicativo tem acesso ao conector de Open Finance do seu banco. A disponibilidade depende do ambiente e dos conectores habilitados no painel. [Credenciais no Pluggy](https://v2.docs.pluggy.ai/en/docs/integration-checklist/api-keys) · [Conectores e ambiente de produção](https://v2.docs.pluggy.ai/en/docs/get-started/faq)
2. No Securo, abra **Configurações Admin → Conexões bancárias → Pluggy**. Preencha **ID do cliente** e **Segredo do cliente** e salve. O Securo guarda as credenciais criptografadas. **Configurado** confirma que os campos foram preenchidos. A abertura do Pluggy Connect no passo seguinte é o primeiro teste com o provedor. [Configuração de provedores no Securo][providers]
3. Em **Contas**, use **Conectar banco**, selecione **Pluggy** e continue até o Pluggy Connect. Escolha o conector identificado como Open Finance e conclua o consentimento no fluxo do banco. Revise as contas e os dados que serão compartilhados antes de autorizar.
4. Aguarde a primeira sincronização. Em **Contas**, confirme que a conexão está ativa e tem uma data de última sincronização. Abra as transações e compare o período e algumas compras com o extrato. Repita para cada banco que deve entrar no total.

Para experimentar sem consentimento bancário, crie um workspace de teste pelo seletor de workspaces, adicione uma conta manual em BRL e lance uma despesa fictícia de R$ 42,50 com data deste mês. Confirme que ela aparece em **Transações**. Use esse workspace ao gerar o token para testar com o Claude.

## 5. Confira o MCP e gere um token

A configuração do fork inicia o MCP junto com o Securo. No VPS, em `/opt/securo`, rode o [verificador do fork][check] e consulte o status do serviço.

```bash
deploy/check-selfhost.sh --live
curl -fsS "http://$(tailscale ip -4):8765/health"
```

O script deve mostrar que o MCP consegue ler tabelas, que as tentativas de `INSERT`, `UPDATE`, `DELETE` e `CREATE` foram bloqueadas e terminar com `selfhost live check OK`. O `/health` deve retornar `status: ok` e `tools: 28`. Esse status funciona sem token e serve para verificar que o processo responde.

Deixe `MCP_WRITE_TOOLS` ausente ou vazio. Nesta revisão, isso esconde e bloqueia as ferramentas de escrita. O MCP também usa a conta `securo_mcp_ro` no PostgreSQL, com `SELECT` nas tabelas concedidas e transações em modo somente leitura por padrão. As permissões de escrita nas tabelas continuam ausentes mesmo em uma transação explicitamente aberta para escrita. Essas proteções valem para o MCP. Você continua podendo editar os lançamentos pela interface do Securo. [Regras do fork][fork] · [Permissões no PostgreSQL][role]

Na interface, escolha o workspace a consultar. Vá em **Agentes → Provedores de IA → Acesso MCP externo → Gerar token**. A emissão exige um membro com permissão de edição no workspace. O token fica vinculado ao usuário e ao workspace escolhidos, com a validade exibida na tela. A proteção contra escrita vem da configuração do servidor e do banco. Copie o token na hora e guarde-o em um gerenciador de senhas. [Emissão do token][tokens] · [Tela de acesso MCP][panel]

No computador, no mesmo terminal do passo 2, cole o token quando solicitado. A entrada fica oculta. As consultas usam o [mesmo formato de requisição da tela do Securo][panel].

```bash
export SECURO_MCP_URL="http://$SECURO_IP:8765/mcp"
read -r -s -p 'Token MCP do Securo: ' SECURO_MCP_TOKEN
printf '\n'
export SECURO_MCP_TOKEN

curl -fsS "$SECURO_MCP_URL" \
  -H "Authorization: Bearer $SECURO_MCP_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'

curl -fsS "$SECURO_MCP_URL" \
  -H "Authorization: Bearer $SECURO_MCP_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"list_accounts","arguments":{}}}'

curl -fsS "$SECURO_MCP_URL" \
  -H "Authorization: Bearer $SECURO_MCP_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"propose_create_asset","arguments":{}}}'
```

A lista deve conter `list_accounts` e `get_dashboard_snapshot`, com as propostas de escrita ausentes. A segunda consulta deve devolver as contas do workspace com `isError: false`. A terceira deve responder com `-32602` e `Unknown tool`. [Implementação do MCP na revisão usada][mcp]

## 6. Conecte o Claude Code e faça a primeira pergunta

Use o **Claude Code no terminal do seu computador**, conectado à mesma rede privada do VPS. O cliente fala com o Securo pela VPN, mas envia os dados usados na conversa ao modelo da Anthropic. Use o Claude deste teste com dados fictícios. Para consultar dados reais sem enviá-los a um serviço de IA externo, use um agente com modelo local que aceite Streamable HTTP e o mesmo cabeçalho Bearer. Outra opção é o agente integrado do Securo com um [provedor Ollama local][agents]. [Conexões MCP no Claude Code](https://code.claude.com/docs/en/mcp)

Se precisar instalar o cliente, siga a [instalação do Claude Code para sua plataforma](https://code.claude.com/docs/en/quickstart). Em Bash no Linux, macOS ou WSL, a [instalação com versão explícita](https://code.claude.com/docs/en/setup#install-a-specific-version) funciona assim.

```bash
curl -fsSL https://claude.ai/install.sh | bash -s 2.1.358
claude --version
```

Use uma pasta nova para o teste. O comando salva a conexão só para essa pasta e guarda referências às variáveis exportadas no passo 5. Continue no mesmo terminal. [Configuração JSON no Claude Code](https://code.claude.com/docs/en/mcp#add-mcp-servers-from-json-configuration)

```bash
mkdir -p ~/securo-claude-teste
cd ~/securo-claude-teste
claude mcp add-json --scope local securo '{"type":"http","url":"${SECURO_MCP_URL}","headers":{"Authorization":"Bearer ${SECURO_MCP_TOKEN}"}}'
claude mcp list
claude
```

O `claude mcp list` deve mostrar `securo` como conectado. Se for o primeiro uso, siga o login do Claude Code. Na sessão, abra `/mcp` para conferir a conexão. Então pergunte:

> Quanto eu já gastei esse mês?

Para conferir o resultado, peça que mostre o período, a moeda, as contas incluídas e eventuais lacunas de sincronização. Compare com **Gastos do mês** no painel do Securo do mesmo workspace. Se você lançou apenas a despesa fictícia, espere R$ 42,50. Em uma análise real, confira se transferências entre suas contas e o pagamento da fatura ficaram fora da soma das compras. Se faltarem contas ou dias, trate o número como parcial.

## 7. Resolva problemas ou desfaça a instalação

| Sintoma | O que conferir |
| --- | --- |
| O navegador não abre o Securo | Repita o `tailscale ping` e confira `docker compose ps -a` no VPS. Se o servidor reiniciou sem o endereço da VPN pronto, confirme `tailscale ip -4` antes de rodar `docker compose up -d` de novo. |
| Compose falha ou um serviço reinicia | Confira a versão do Compose e rode `docker compose logs --tail=80 migrate db-roles backend mcp-server` no VPS. Use os logs localmente. |
| Pluggy configurado, mas o banco não aparece | Confira o aplicativo e os conectores habilitados no painel do Pluggy. Se a conexão já existe e pede autenticação, reconecte a existente em **Contas** e confira a nova sincronização. |
| A chamada ao MCP devolve 401 | Confira o token e sua validade. Gere outro no workspace correto e carregue-o no terminal de novo. |
| O MCP funciona no terminal, mas o Claude não conecta | Abra o Claude a partir de `~/securo-claude-teste`, no terminal com as variáveis exportadas. Confira o estado da conexão em `/mcp`. |
| Aparece alguma ferramenta de escrita ou o teste do banco falha | Pare o acesso do agente. Confira se `MCP_WRITE_TOOLS` está ausente ou vazio no ambiente e no `.env`. Restaure a configuração do fork, execute `docker compose run --rm db-roles`, recrie o MCP com `docker compose up -d --force-recreate mcp-server` e repita o passo 5. |

Para remover o conector local, saia do Claude e execute no seu computador.

```bash
cd ~/securo-claude-teste
claude mcp remove --scope local securo
unset SECURO_MCP_TOKEN SECURO_MCP_URL
claude mcp list
```

Confira que `securo` saiu da lista. O token continua válido até expirar ou até a rotação da chave. Para revogar tokens já emitidos, entre como administrador no VPS e rode os comandos abaixo. O script do fork gera uma nova chave para o MCP e preserva a `SECRET_KEY` do aplicativo. [Instrução de revogação na tela do Securo][panel]

```bash
cd /opt/securo
sed -i '/^AGENTS_MCP_JWT_SECRET=/d' .env
deploy/init-env.sh
docker compose up -d --build
```

A rotação invalida todos os tokens MCP emitidos com a chave anterior. Confira que um token antigo recebe 401 e gere novos tokens para os clientes que você quiser manter.

Para remover tudo, primeiro desconecte os bancos em **Contas**, revogue os consentimentos em cada instituição e desative as credenciais do aplicativo correspondente no Pluggy. Exporte os dados que quiser guardar, antes de remover os volumes.

No VPS, na pasta da instalação, use o primeiro comando para parar o projeto e manter os dados. Use o segundo somente se pretende apagar os volumes do projeto, incluindo o banco de dados. A pasta de instalação, o `.env` e backups em disco ficam fora desses volumes. Depois de conferir o que quer guardar, remova a pasta da instalação separadamente. [Referência do Docker Compose](https://docs.docker.com/reference/cli/docker/compose/down/)

```bash
cd /opt/securo
docker compose down
# Exclusão definitiva dos volumes deste projeto:
docker compose down --volumes
```

Confirme com `docker compose ps -a` que os serviços foram removidos. Para apagar também os arquivos da instalação e os backups que estiverem nela, execute `rm -rf -- /opt/securo` depois de guardar o que precisa. Se criou a rede privada só para este VPS, remova o dispositivo na [página Machines do Tailscale](https://login.tailscale.com/admin/machines) depois que terminar a remoção no servidor.

[fork]: https://github.com/Joaovsales/securo/blob/7d194808ddd552a87dd8e1d3/FORK.md
[compose]: https://github.com/Joaovsales/securo/blob/7d194808ddd552a87dd8e1d3/deploy/docker-compose.selfhost.yml
[providers]: https://github.com/Joaovsales/securo/blob/7d194808ddd552a87dd8e1d3/docs/provider-settings.md
[check]: https://github.com/Joaovsales/securo/blob/7d194808ddd552a87dd8e1d3/deploy/check-selfhost.sh
[role]: https://github.com/Joaovsales/securo/blob/7d194808ddd552a87dd8e1d3/deploy/db/mcp-readonly-role.sql
[tokens]: https://github.com/Joaovsales/securo/blob/7d194808ddd552a87dd8e1d3/backend/app/agents/api/mcp_tokens.py
[panel]: https://github.com/Joaovsales/securo/blob/7d194808ddd552a87dd8e1d3/frontend/src/components/agents/mcp-external-panel.tsx
[mcp]: https://github.com/Joaovsales/securo/blob/7d194808ddd552a87dd8e1d3/backend/mcp_server/main.py
[agents]: https://github.com/Joaovsales/securo/blob/7d194808ddd552a87dd8e1d3/docs/adr/0014-ai-agents-module.md
