# Revisa

[![CI](https://github.com/JR8705/Revisa/actions/workflows/ci.yml/badge.svg)](https://github.com/JR8705/Revisa/actions/workflows/ci.yml)
![Cobertura](https://img.shields.io/badge/cobertura-%E2%89%A5%2095%25-brightgreen)

> **English summary:** Revisa is a REST API (Python 3.14, FastAPI, SQLAlchemy 2, PostgreSQL 16) that records vehicle maintenance and flags suspicious items in auto repair quotes: inflated labor, duplicated items, zero-value items, prices above a reference range and parts replaced too recently. It was built with a security-first mindset: Argon2 password hashing, JWT auth, per-owner data isolation tested against IDOR, race-condition-safe rate limiting and row locks, fuzzing with Schemathesis, and a CI pipeline (lint, 1255 tests against a real PostgreSQL with at least 95% coverage, secret scanning, dependency and container image scanning) that gates every deploy to Render + Neon. Quote items are entered by hand today; AI extraction from a photo or PDF of the quote is planned.

Aplicativo para registrar manutenções de veículos e **analisar orçamentos de oficina**. Quem não entende de mecânica recebe um orçamento e não sabe se está caro; o Revisa compara cada item com faixas de preço, com o que outros usuários pagaram no mesmo carro e com o histórico do veículo, e sinaliza cobranças suspeitas antes de o serviço ser aprovado. Hoje os itens do orçamento são lançados à mão; a extração automática por IA, a partir de foto ou PDF, é **planejada**.

**API publicada:** https://revisa-api-cmio.onrender.com · **Documentação interativa (Swagger):** https://revisa-api-cmio.onrender.com/docs

> ⏳ **Primeiro acesso lento:** a API roda no plano gratuito do Render e dorme depois de 15 minutos sem uso. O primeiro pedido acorda o servidor e pode levar cerca de um minuto; os seguintes são imediatos.

## Stack

| Camada | Tecnologia |
|---|---|
| API | Python 3.14, FastAPI, Pydantic |
| Banco | PostgreSQL 16, SQLAlchemy 2, Alembic (migrações) |
| Autenticação | JWT (PyJWT), hash de senha Argon2 |
| Testes | Pytest contra PostgreSQL real, pytest-cov (mínimo de 95% no CI), Schemathesis (fuzzing) |
| Infraestrutura | Docker (imagem não root), GitHub Actions, Render (API) e Neon (banco) |

## Destaques de segurança

Cada item tem teste automatizado; os detalhes (cenário de ataque, defesa e a prova de que o teste cai se a defesa for removida) estão em [`docs/seguranca.md`](docs/seguranca.md).

- **Senhas com Argon2** e **login com resposta igual** para e-mail inexistente e senha errada (mesma mensagem e tempo equivalente), para não revelar quais contas existem.
- **JWT** assinado com segredo lido do ambiente; a API não sobe sem ele ou com ele curto demais. Os testes cobrem 16 formas de token forjado.
- **Sessão com renovação e logout:** token de acesso de 15 minutos e token de renovação com rotação; reusar um token de renovação já trocado fecha a sessão (sinal de cópia). O banco guarda só o hash SHA-256 do token. O logout derruba na hora até o token de acesso daquela sessão.
- **Isolamento entre usuários:** o dono dos dados entra no `WHERE` de toda consulta, inclusive nos recursos aninhados (orçamento → veículo → usuário). Recurso de outro usuário responde 404, como se não existisse. Testado contra IDOR direto, aninhado e lateral.
- **Limite de tentativas** no login (por e-mail e por IP), no cadastro e na exclusão da conta (por conta), com 429 e `Retry-After`. Um teste de rajada achou uma corrida (30 logins simultâneos passavam pelo limite de 5); a correção checa e registra na mesma trava.
- **Concorrência:** aprovar e recusar o mesmo orçamento ao mesmo tempo é serializado com trava de linha (`SELECT ... FOR UPDATE`).
- **Validação de entrada:** schemas com `extra="forbid"`; byte nulo, `Infinity` e ids acima do limite do `INTEGER` viram 422, nunca 500 (achados por fuzzing e corrigidos). As listagens são paginadas com teto de 100 itens por página.
- **Privacidade na comparação com a comunidade:** só valores agregados (mediana), com no mínimo 5 usuários diferentes, contando só contas com mais de 30 dias.
- **CORS restrito:** sem credenciais; o cabeçalho `Authorization` só sai do navegador para as origens da lista fixa `CORS_ORIGENS` (vazia em produção), então nenhum site de terceiros chama rotas autenticadas.
- **App Expo com sessão segura:** renovação em fila única (duas renovações juntas derrubariam a sessão), token de renovação no `expo-secure-store` no celular e só na memória na web, nenhum token em log.
- **Cadeia de suprimentos:** actions fixadas por SHA, gitleaks no histórico inteiro, `pip-audit` nas dependências e trivy na imagem Docker a cada push; o deploy só acontece com os 4 checks verdes.

## Arquitetura

```mermaid
flowchart LR
    cliente["Cliente<br/>(Swagger, app Expo)"] -->|HTTPS + JWT| api
    subgraph render["Render: contêiner Docker, usuário não root"]
        api["FastAPI<br/>api/main.py"] --> validacao["Schemas Pydantic<br/>api/schemas.py"]
        api --> limite["Limite de tentativas<br/>api/limite.py"]
        api --> regras["Regras e alertas<br/>api/regras.py, api/alertas.py"]
        api --> orm["SQLAlchemy<br/>dono no WHERE"]
    end
    orm -->|TLS| banco[("Neon<br/>PostgreSQL 16")]
    ci["GitHub Actions<br/>lint · test · seguranca · imagem"] -->|deploy só com CI verde| render
```

## Testar pelo Swagger

1. Abra https://revisa-api-cmio.onrender.com/docs (lembre do primeiro acesso lento).
2. `POST /usuarios`: crie sua conta.
3. `POST /login`: copie o `access_token` da resposta.
4. Clique em **Authorize**, cole só o token (sem a palavra `Bearer`) e confirme.
5. `POST /oficinas`: crie a sua oficina primeiro (só o `nome` é obrigatório); cada usuário tem as próprias oficinas. Depois `POST /veiculos` → `POST /veiculos/{id_veiculo}/orcamentos` (use o `id` da sua oficina) → `POST .../itens` (os ids de categoria vêm de `GET /categorias`) → `GET .../alertas`. Experimente lançar o mesmo item duas vezes ou mão de obra alta. `GET /veiculos`, `GET /veiculos/{id_veiculo}/orcamentos` e `GET /oficinas` listam o que é seu, 50 por página (`limite` e `deslocamento` mudam a página); `GET /usuarios/me` mostra a sua conta.
6. Para ver o isolamento: crie uma segunda conta, faça login com ela e tente ler o veículo da primeira. A resposta é 404.
7. No fim, `DELETE /usuarios/me` com `{"senha": "<a sua senha>"}` apaga a conta e tudo o que ela tem.

## Como rodar localmente

**Com Docker** (sobe a API e um PostgreSQL local):

```bash
cp .env.example .env            # preencha o JWT_SECRET (ver abaixo)
docker compose up --build -d    # API em http://127.0.0.1:8000/docs
docker compose down -v          # desliga e apaga o banco local
```

**Sem Docker** (Python 3.11 ou superior, o CI usa 3.14; PostgreSQL 14 ou superior):

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
createdb revisa
psql -d revisa -f database/schema.sql -f database/catalogo.sql
cp .env.example .env            # preencha DATABASE_URL e JWT_SECRET
uvicorn api.main:app --reload   # http://127.0.0.1:8000/docs
```

Para gerar o `JWT_SECRET`: `python -c "import secrets; print(secrets.token_hex(32))"`. O `.env` está no `.gitignore`; nenhuma senha ou chave fica no código.

**Testes** (precisam de um banco chamado `bdrevisa_teste`; o `conftest.py` recusa qualquer outro nome):

```bash
pip install -r requirements_dev.txt
createdb bdrevisa_teste
psql -d bdrevisa_teste -f database/schema.sql -f database/seed.sql
pytest --cov                    # 1255 testes; pytest -m "not lento" pula os mais demorados
```

Detalhes de cada passo, decisões da imagem Docker e da publicação: ver [Documentação técnica](#documentação-técnica).

## O que aprendi

- **Teste de concorrência acha o que teste comum não acha.** O limite de login e a aprovação de orçamento passavam em todos os testes sequenciais; só a rajada simultânea mostrou a corrida (TOCTOU). A correção foi no banco e na trava, não no código da rota.
- **Posse de dados precisa estar na consulta, não depois dela.** Buscar o registro e só então comparar o dono abre caminho para IDOR aninhado; o dono entra no `WHERE`, e a consulta seguinte usa o objeto já validado, nunca o id da URL.
- **Entrada estranha derruba API.** O fuzzing com Schemathesis achou 500 com byte nulo; a mesma classe de erro apareceu com `Infinity` e ids gigantes. Hoje toda entrada inválida vira 422.
- **Ferramenta de segurança também precisa ser testada.** As regras padrão do gitleaks não pegavam URL de banco com senha; foi preciso uma regra própria, conferida com um commit de teste.
- **Mutação mede o teste.** Teste verde não prova que a defesa está protegida; por isso toda defesa nova é quebrada de propósito para confirmar que algum teste cai.

## Próximos passos

- Upload do orçamento (foto ou PDF) e extração automática dos itens por IA (planejada; hoje os itens são lançados à mão).
- Alertas que faltam: `ITEM_GENERICO`, `CONSUMIVEL_CARO` e comparação com orçamento concorrente.
- Limite de tentativas em armazenamento externo (hoje fica em memória e só vale com uma instância).
- Rotas para alterar e apagar oficinas (orçamento e item pendentes já podem ser corrigidos e apagados).
- App Expo: faltam as telas de manutenções e de exclusão da conta; depois, a versão web publicada.

Lista completa: [Roadmap](#roadmap) e [Limitações conhecidas](#limitações-conhecidas).

---

# Documentação técnica

## O problema

Quem não entende de mecânica não tem como saber se um orçamento está caro, se um item é desnecessário ou se aquela peça já foi trocada há pouco tempo. O Revisa usa o histórico do próprio veículo e uma base de preços de referência para responder a essas perguntas.

## Funcionalidades planejadas

- Cadastro de veículos e histórico de manutenções
- Registro de orçamentos, com itens separados em peça e mão de obra
- Extração automática dos itens a partir de foto ou PDF do orçamento, por IA (planejada; ainda não existe)
- Comparação do preço de cada item com o que outros usuários pagaram no mesmo carro
- Orçamento aprovado vira registro de manutenção
- Alertas automáticos na análise do orçamento:

| Alerta | Quando dispara |
|---|---|
| `TROCA_RECENTE` | A mesma categoria foi trocada há poucos km ou meses |
| `PRECO_ACIMA_MEDIA` | Valor acima da faixa de referência ou de um orçamento concorrente |
| `MAO_OBRA_ALTA` | Mão de obra desproporcional ao total |
| `ITEM_DUPLICADO` | Mesmo item lançado mais de uma vez |
| `ITEM_GENERICO` | Descrição vaga, sem discriminação do que será feito |
| `CONSUMIVEL_CARO` | Consumíveis (estopa, graxa, etc.) acima do esperado |
| `VALOR_ZERADO` | Item sem valor, que pode virar cobrança depois |

Já funcionam: `MAO_OBRA_ALTA`, `ITEM_DUPLICADO`, `VALOR_ZERADO`, `PRECO_ACIMA_MEDIA` (contra a faixa de referência) e `TROCA_RECENTE` (ver [Alertas do orçamento](#alertas-do-orçamento)). A comparação com orçamento concorrente, `ITEM_GENERICO` e `CONSUMIVEL_CARO` vêm depois.

## Modelo de dados

O diagrama do banco está em [`database/modelo.dbml`](database/modelo.dbml), escrito em DBML e atualizado junto com cada migração. Para ver o desenho, abra o [dbdiagram.io](https://dbdiagram.io/d) e cole o conteúdo do arquivo no editor: o diagrama é gerado na hora, sempre igual ao modelo atual.

| Tabela | Função |
|---|---|
| `usuarios` | Donos dos veículos |
| `veiculos` | Veículos de cada usuário |
| `oficinas` | Oficinas que emitem os orçamentos; cada usuário cadastra as suas |
| `orcamentos` | Orçamento de uma oficina para um veículo |
| `itens_orcamento` | Cada linha do orçamento (peça ou mão de obra) |
| `categorias_item` | Catálogo que padroniza os itens e guarda os intervalos de troca |
| `precos_referencia` | Faixa de preço (mínimo e máximo) esperada por categoria |
| `manutencoes` | Serviço realizado: a partir de um orçamento aprovado ou lançado sem orçamento |
| `manutencoes_categorias` | Categorias trocadas numa manutenção sem orçamento (alimentam a troca recente) |

### Decisões de modelagem

- **Itens categorizados:** oficinas escrevem o mesmo item de formas diferentes. A tabela `categorias_item` padroniza os itens e permite comparar preços e detectar trocas recentes.
- **Total não armazenado:** o valor do orçamento é calculado pela soma dos itens, o que evita divergência entre o total e os itens.
- **Uma manutenção por orçamento:** a chave estrangeira `manutencoes.id_orcamento` é única.
- **Manutenção sem orçamento:** `id_orcamento` aceita vazio e `manutencoes.id_veiculo` é obrigatório. Uma chave estrangeira composta (`id_orcamento`, `id_veiculo`) → `orcamentos (id, id_veiculo)` garante que, quando há orçamento, ele é do mesmo veículo. O `CHECK` `ck_manutencoes_descricao_sem_orcamento` exige descrição na manutenção sem orçamento e proíbe na de orçamento, cujas peças estão nos itens.
- **Oficina privada:** cada oficina tem dono (`oficinas.id_usuario`), e o orçamento só aceita oficina do próprio usuário. A coluna aceita vazio só por causa das oficinas antigas, de antes da mudança: sem dono, elas ficam fora da lista e de orçamentos novos.
- **Quilometragem no orçamento e na manutenção:** registra o km no momento do serviço, base dos alertas de troca recente.
- **Preço de referência em faixa:** `precos_referencia` guarda mínimo e máximo, com a origem do dado (manual, histórico ou externo).
- **Motorização padronizada:** em vez de um texto livre como "1.0 Turbo" (que poderia ser escrito "1.0T" ou "1.0 TSI"), o veículo tem `combustivel` (tipo `tipo_combustivel`: FLEX, GASOLINA, ETANOL, DIESEL, ELETRICO, HIBRIDO), `cilindrada` e `turbo`, que permitem comparar veículos e preços. O campo `motor` virou uma descrição complementar opcional. Só o combustível é obrigatório, porque nem todo dono sabe a cilindrada; `turbo` assume `false` quando não informado.
- **Regras no banco:** restrições `CHECK` impedem quilometragem negativa, quantidade zerada, faixa de preço invertida, cilindrada zero ou negativa e cilindrada em veículo elétrico (a regra `ck_veiculos_combustivel_cilindrada`; o híbrido tem cilindrada).

## Tecnologias

| Camada | Tecnologia |
|---|---|
| Banco de dados | PostgreSQL |
| Back-end | Python, FastAPI, SQLAlchemy, Alembic |
| Segurança | argon2 (hash de senha), PyJWT (token), email-validator |
| Qualidade | ruff (lint e formatação), configurado no `pyproject.toml` |
| Testes | pytest e pytest-cov, contra um PostgreSQL real |
| Segurança do pipeline | pre-commit, gitleaks, pip-audit, Schemathesis, regras `S` do ruff, Dependabot (ver [Segurança do pipeline](#segurança-do-pipeline)) |
| Infraestrutura | GitHub Actions (ruff, pytest e verificações de segurança a cada push); imagem Docker da API, varrida pelo trivy |

## Como rodar o banco

Pré-requisito: PostgreSQL 14 ou superior.

```bash
createdb revisa
psql -d revisa -f database/schema.sql
psql -d revisa -f database/seed.sql
psql -d revisa -f database/queries.sql
```

Os arquivos devem ser executados nessa ordem. Também é possível abri-los em um cliente como o DBeaver.

O `queries.sql` traz as consultas usadas para validar o modelo, cada uma com o resultado esperado em comentário.

## Como rodar a API

Pré-requisitos: Python 3.11 ou superior (o CI usa o 3.14) e o banco criado conforme a seção anterior.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # Linux e macOS
pip install -r requirements.txt
```

Para desenvolver (ruff, pytest, Schemathesis, pre-commit e as bibliotecas dos testes), use `pip install -r requirements_dev.txt`, que já inclui o `requirements.txt`. Uma vez por clone, instale os ganchos do pre-commit (o gitleaks precisa estar no `PATH`; no Windows: `winget install Gitleaks.Gitleaks`):

```bash
pre-commit install              # ruff e gitleaks passam a rodar sozinhos em cada commit
pre-commit run --all-files      # confere o repositório inteiro uma vez
```

Antes de cada commit:

```bash
pytest
```

Se o ruff corrigir um arquivo, o commit falha na primeira vez: `git add` de novo e repita. Se o gitleaks barrar, o arquivo tem um segredo: tire o segredo, **nunca use `--no-verify`**.

As regras do ruff ficam no `pyproject.toml` (as mesmas que o CI usa). Como rodar os testes: ver [Testes automatizados](#testes-automatizados).

A conexão com o banco e o segredo do token são lidos de variáveis de ambiente, nunca escritos no código. Copie o modelo e preencha:

```bash
cp .env.example .env            # Windows: copy .env.example .env
```

| Variável | O que é |
|---|---|
| `DATABASE_URL` | Endereço do PostgreSQL, com usuário e senha |
| `JWT_SECRET` | Segredo que assina os tokens. Mínimo de 32 caracteres |

Para gerar um `JWT_SECRET` forte:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

O `.env` está no `.gitignore`, então senha e segredo não vão para o repositório. Se uma variável estiver faltando (ou o `JWT_SECRET` for curto demais), a API para na inicialização com uma mensagem que cita apenas o nome da variável, sem expor o valor.

Para testar a conexão e subir o servidor:

```bash
python api/database.py          # deve imprimir: Conexão bem-sucedida! O banco respondeu: 1
alembic upgrade head            # aplica as migrações que faltarem; banco criado antes de 09/12/2026: ver "Migrações do banco"
uvicorn api.main:app --reload
```

**Usuários do seed:** o `seed.sql` traz usuários de exemplo com um hash de senha **inválido de propósito** (o repositório não publica credenciais). Eles existem para ser donos dos veículos de exemplo, mas **não fazem login**. Para testar a API, cadastre um usuário novo em `POST /usuarios`.

### Rodar com Docker

O `compose.yaml` sobe a API e um PostgreSQL só para uso local, já com o `schema.sql` e o `catalogo.sql` carregados. O `JWT_SECRET` vem do `.env`.

```bash
docker compose up --build -d
docker compose exec api id      # uid=10001: a API não roda como root
docker compose down -v          # desliga e apaga o banco local
```

A API fica em `http://127.0.0.1:8000/docs`, acessível só da própria máquina.

Decisões da imagem (`Dockerfile`):

- **Dois estágios:** o primeiro instala as dependências em um ambiente virtual; o segundo copia só esse ambiente, a `api/` e o `alembic/`. Ferramentas de desenvolvimento, testes e exercícios não entram.
- **Lista branca no `.dockerignore`:** tudo é ignorado, menos o que a imagem precisa. O `.env` e o `.git` nunca chegam ao contexto do build, mesmo que alguém acrescente um `COPY . .` por engano.
- **Usuário não root (`uid` 10001):** se uma falha na API permitir executar comandos, eles rodam sem privilégio. No `compose.yaml` o contêiner ainda tem sistema de arquivos somente leitura, nenhuma *capability* e limite de 512 MB de memória.
- **Migrações na subida:** o contêiner roda `alembic upgrade head` antes do `uvicorn`. O banco criado pelo `schema.sql` já nasce com a versão registrada, então num banco novo o `upgrade` não tem nada a fazer (ver [Migrações do banco](#migrações-do-banco-alembic)).
- **Segredos fora da imagem:** `DATABASE_URL` e `JWT_SECRET` chegam por variável de ambiente.

**Banco de produção:** `database/schema.sql` e depois `database/catalogo.sql` (categorias e faixas de preço; oficina tem dono e é cadastrada pelo usuário). O `seed.sql` é só para desenvolvimento e testes: ele apaga tudo e cria usuários de exemplo. O `tests/test_catalogo.py` confere que o catálogo continua igual às linhas do seed, sem dados de teste (oficinas incluídas) e sem nada que apague.

| Variável | O que é |
|---|---|
| `PORT` | porta do `uvicorn` no contêiner (padrão 8000) |
| `PROXIES_CONFIAVEIS` | quantos proxies de confiança existem na frente da API (padrão 0) |
| `CORS_ORIGENS` | origens, separadas por vírgula, que podem mandar o token pelo navegador (padrão: nenhuma). Só `http(s)://host[:porta]` em minúsculas, sem barra, sem `*`; fora disso a API não sobe. Em desenvolvimento, `http://localhost:8081` (o app web do Expo); em produção, vazia |

### Publicação (Render + Neon)

A API está publicada no plano gratuito do [Render](https://render.com) (o contêiner deste `Dockerfile`) com o banco no plano gratuito do [Neon](https://neon.com) (PostgreSQL 16), os dois na mesma região (Virgínia, EUA). Custo zero; em troca, a API dorme depois de 15 minutos sem acesso e o primeiro pedido seguinte leva cerca de um minuto.

| Decisão | Como ficou | Por quê |
|---|---|---|
| Banco | `schema.sql` + `catalogo.sql` carregados pelo editor de SQL do Neon | o `seed.sql` nunca vai para produção |
| Conexão com o banco | direta (sem o *pooler* do Neon), com `sslmode=require` e o prefixo `postgresql+psycopg://` | o *pooler* troca de conexão a cada transação, o que não combina com as consultas preparadas do `psycopg` |
| Segredos | `DATABASE_URL` e `JWT_SECRET` só no painel do Render; o `JWT_SECRET` foi sorteado lá | nenhum segredo de produção passa pelo repositório, pelo `.env` local ou pelo terminal |
| Acesso ao GitHub | o Render enxerga só este repositório | se a conta da hospedagem for comprometida, o estrago para aqui |
| Deploy | automático, **só depois de o CI passar** (`lint`, `test`, `seguranca`, `imagem`) | um commit com teste vermelho ou vulnerabilidade na imagem não chega ao ar |
| Migrações | `alembic upgrade head` na subida do contêiner | o banco acompanha o código a cada deploy |

**Medição do `PROXIES_CONFIAVEIS`:** uma rota temporária de diagnóstico (PRs #11 e #12, já removida) mostrou o `X-Forwarded-For` que chega à API. O Render acrescenta **dois** endereços depois do cliente (a Cloudflare e o proxy interno), então o cliente é o **terceiro a partir do fim**: `PROXIES_CONFIAVEIS=3`. Conferido com um cabeçalho forjado (`X-Forwarded-For: 9.9.9.9`): o endereço falso entra no começo da lista e é ignorado.

| `PROXIES_CONFIAVEIS` | IP usado pelo limite | Efeito |
|---|---|---|
| 0 ou 1 | proxy interno do Render | todos os clientes dividem um contador |
| 2 | servidor da Cloudflare | clientes do mesmo servidor dividem o contador |
| **3** | **cliente** | **correto** |
| 4 | o que o cliente escrever | o limite por IP deixa de valer |

**Teste de fumaça (15/11/2026, na URL pública):** 401 sem token; cadastro de dois usuários e 409 no e-mail repetido; login dos dois; um usuário não lê o veículo do outro nem cria orçamento nele (404 nos dois casos); cinco logins errados dão 401 e o sexto dá 429 com `Retry-After`. Os dados do teste foram apagados em seguida.

### Catálogo público e CORS

`GET /categorias` é a única rota de dados sem token: devolve o catálogo compartilhado de categorias (`id`, `nome`, `grupo`, `intervalo_km`, `intervalo_meses`), sem dono, para um aplicativo mostrar o que cada item é e quando costuma ser trocado. Os preços de referência **não** são expostos. O `response_model` é a lista branca.

`GET /` também é pública e devolve só o nome e a versão da API (`{"nome": "Revisa API", "versao": "0.1.0"}`), os mesmos do título do `/docs`, para conferir se o serviço está no ar. Não lê o banco.

O CORS tem dois modos, escolhidos pela origem do pedido (`CorsPorOrigem` em `api/main.py`):

- **Qualquer origem:** `GET` e `POST` com JSON (`Content-Type`), sem credenciais e **sem o cabeçalho `Authorization`**, com o `Retry-After` do 429 exposto. Um site qualquer consegue ler o catálogo, cadastrar e entrar, mas não chama as rotas com token (o pedido de verificação do navegador recebe 400) nem usa `PATCH`, `PUT` ou `DELETE`.
- **Origens da lista `CORS_ORIGENS`:** além disso, `Authorization`, `PATCH` e `DELETE`, ainda sem credenciais (o token vai no cabeçalho, não em cookie). A comparação é exata: `http://localhost:8081.atacante.example`, `https://localhost:8081` ou `http://127.0.0.1:8081` caem no modo público. Em produção a lista é vazia, então nada muda lá até a versão web ser publicada.

Aplicativos nativos não passam por CORS.

### App (Expo)

O app fica em `app/` (TypeScript, Expo SDK 58, `expo-router`). Já tem cadastro, login e logout; a tela inicial com a lista de veículos (paginada, com "Carregar mais"); cadastrar, editar e apagar veículo (com confirmação); a lista e o cadastro de oficinas; e os orçamentos do veículo, com itens, alertas, comparação de preços, aprovação e recusa. Manutenções e a conta vêm nos próximos PRs.

```bash
# terminal 1: a API local, com CORS_ORIGENS=http://localhost:8081 no .env
uvicorn api.main:app --reload

# terminal 2: o app no navegador, em http://localhost:8081
cd app
npm ci --ignore-scripts         # instala o que está no package-lock.json, sem rodar scripts de instalação
cp .env.example .env            # EXPO_PUBLIC_API_URL=http://localhost:8000
npm run web

npm test                        # testes das telas e da sessão (jest); o CI roda com CI=true
npm run lint && npm run tipos   # ESLint e checagem de tipos
npm run auditoria               # npm audit: falha com qualquer vulnerabilidade fora da lista aceita
```

No celular, o Expo Go lê o QR code do `npx expo start`; o `EXPO_PUBLIC_API_URL` precisa apontar para o IP do PC na rede de casa ou para a API de produção.

Sessão no app (`app/src/sessao/cliente.ts`), seguindo as regras de "Para o app":

- **Token de acesso só na memória.** O token de renovação vai para o `expo-secure-store` no celular (chaveiro do iOS, Keystore do Android) e fica **só na memória** na web: sem `localStorage`, `sessionStorage`, `indexedDB` ou cookie (o ESLint barra esses nomes no código do app). Recarregar a página na web pede a senha de novo.
- **Renovação em fila única:** vários 401 juntos fazem uma renovação só, e os pedidos esperam e repetem com o token novo; um 401 que chega depois de outra renovação repete sem renovar de novo.
- **O token de renovação novo é guardado antes** de qualquer pedido repetido.
- **Renovação sem resposta não é repetida:** a sessão é tratada como perdida e o app pede a senha. `401`, `422` ou erro do servidor na renovação também apagam o token.
- **429 na renovação** mantém o mesmo token, mostra quanto esperar e não tenta renovar de novo antes do `Retry-After`, sem mandar para o login.
- **Ao abrir o app:** só a sessão perdida manda para o login; 429, falta de rede ou erro do servidor mostram um aviso com "Tentar de novo" e mantêm o token.
- **Logout:** espera a renovação em andamento; com 401, renova e repete o logout com o token novo; só apaga o token do aparelho com o 204 (ou quando a API confirma que a sessão já não vale). Com 429, erro do servidor ou sem rede, mantém a sessão e pede para tentar de novo.
- **Envio duplo:** os formulários ignoram o segundo envio enquanto o primeiro não termina (Enter duas vezes não abre duas sessões).
- **Nenhum token em log:** `console` proibido no código do app pelo ESLint.
- **Tipos iguais aos da API:** os tipos da sessão (`app/src/api/tipos.ts`) são escritos à mão, porque o gerador `openapi-typescript` ainda não aceita o TypeScript 6 do SDK 58; o `tests/test_tipos_do_app.py` compara cada campo com o `/openapi.json` e cai se a API mudar.
- **Texto da API vira texto:** as telas usam `Text` do React Native, sem `WebView` nem HTML, então texto vindo do banco não executa script (um teste mostra `<img onerror=...>` como texto).

Telas de veículos e oficinas (`app/src/app/veiculos`, `app/src/app/oficinas`):

- **Todas as telas com dados ficam dentro do guard da sessão** (`Stack.Protected` no `_layout.tsx`); sem sessão, qualquer endereço (`/veiculos/5`, `/oficinas/nova`) abre no login sem chamar a API. Tela nova precisa entrar no guard e na lista do teste `sem sessão, ... abre no login`.
- **Id da URL validado antes de montar o caminho** (`lerId`): só inteiro positivo até 2147483647; `/veiculos/abc` ou `/veiculos/1%2Forcamentos` mostram "Veículo não encontrado." sem chamar a API. A posse continua garantida pela API (404 para veículo de outra pessoa).
- **Paginação** com `limite=20` e `deslocamento`, parando quando vem menos que o limite; a lista recarrega do começo ao voltar para ela, e uma página antiga que chega depois de recarregar é descartada.
- **Formulários** conferem em português, antes de enviar, as mesmas regras da API: obrigatórios, tamanhos, anos de 1886 a 2027 (modelo igual ou 1 maior que fabricação), quilometragem até 6.000.000, elétrico sem cilindrada e o padrão do telefone. Os limites ficam em `app/src/dados/limites.ts`, e o `test_tipos_do_app.py` cai se divergirem da API. A placa nunca volta da API: na edição o campo começa vazio e, em branco, não vai no corpo (mantém a atual).
- **Salvar lento:** "Voltar" fica bloqueado enquanto envia, e o fim do envio só navega se a tela ainda estiver aberta.
- **Apagar pede confirmação na própria tela** (o `Alert` com botões não funciona na web); o 409 de veículo com orçamento ou manutenção aparece como aviso.

Telas de orçamentos (`app/src/app/veiculos/[id]/orcamentos`):

- **Decidir só com os alertas à vista:** o orçamento, os alertas, a comparação e as oficinas carregam juntos; se um falhar, a tela mostra o erro e não oferece "Aprovar" nem "Recusar".
- **Aprovar, recusar e apagar pedem confirmação,** e com a pergunta aberta os itens não abrem, para o conteúdo não mudar entre a leitura e o "Confirmar". Se a API recusar (409 ou 404), a tela recarrega a situação real.
- **Valores no formato brasileiro:** `1.500` é mil e quinhentos e `1.500,90` tem centavos; o que for ambíguo (`0.500`, `1,234`) é recusado. Os números vão para a API como texto e a formatação não usa `float`.
- **Tela sempre atual:** ao voltar de um item ou da edição, tudo é buscado de novo, inclusive os alertas.
- **Orçamento decidido** não mostra botões de mudança, e o endereço direto do formulário mostra que ele não muda mais.

### Migrações do banco (Alembic)

As mudanças na estrutura do banco passam a ser feitas por migrações do Alembic, guardadas em `alembic/versions/` e aplicadas em ordem. O banco é criado pelo `schema.sql` e pelo `seed.sql`; a primeira migração (`162a0455a943`, "base: banco existente") está vazia e representa esse ponto de partida. O `schema.sql` já cria a tabela `alembic_version` com a última migração: um banco recém-criado por ele está na estrutura final e o `alembic upgrade head` não executa nada. Antes disso, o banco nascia sem a versão e o `upgrade` tentava refazer as migrações (o `docker compose up` com banco novo não subia a API). Um banco criado por um `schema.sql` mais antigo, sem a tabela, precisa registrar uma vez a versão **em que foi criado**, e não a `head`: o último `schema.sql` sem a tabela corresponde à `8328f58c2cce`. Registrar `head` num banco antigo pularia, sem aviso, as migrações que vieram depois.

```bash
alembic current                 # mostra a versão atual: c41f8a2d6e09 (head)
alembic upgrade head            # banco existente: aplica as migrações que faltam
alembic stamp 8328f58c2cce      # só banco criado por um schema.sql sem a alembic_version; depois, upgrade head
```

| Migração | O que faz |
|---|---|
| `162a0455a943` | Base: representa o banco criado pelo `schema.sql`, sem executar nada |
| `33cb4c40f5a3` | Torna `veiculos.ano_modelo` obrigatório (`NOT NULL`); o `downgrade` volta a aceitar vazio |
| `5e1c7a9d2b40` | Cria a restrição `ck_manutencoes_km` (`km >= 0`) em `manutencoes`, como já existia no orçamento e no veículo; o `downgrade` apaga a restrição |
| `8328f58c2cce` | Insere as 10 categorias de serviço (ids 31 a 40, grupo `SERVICOS`) e acerta a sequência do id para a próxima categoria não colidir com elas; o `downgrade` apaga essas 10 e é recusado pelo banco se algum item já usar uma delas. Só mexe em dados: o `seed.sql` e o `catalogo.sql` já trazem as mesmas linhas |
| `8cc678661fb5` | Cria `oficinas.id_usuario` (aceita vazio), com a chave estrangeira `fk_oficinas_id_usuario` para `usuarios` e o índice `ix_oficinas_id_usuario`. Não apaga nem altera linhas: as oficinas que já existiam ficam sem dono. O `downgrade` remove a coluna, o que perde o dono das oficinas criadas depois (as linhas continuam) |
| `434945a6f06e` | Cria `sessoes` e `tokens_renovacao`, com `ON DELETE CASCADE` nas duas chaves estrangeiras e nomes explícitos para as restrições e os índices. O `downgrade` apaga as duas tabelas: todo mundo precisa entrar de novo |
| `b7e3c1d9a5f2` | Apaga a tabela `alertas`, que não era usada (os alertas são calculados a cada consulta), e os tipos `tipo_alerta` e `severidade_alerta`. As linhas que houvesse nela se perdem (em produção eram 0, contadas no Neon em 17/12/2026). O `downgrade` recria a tabela vazia, com os mesmos nomes de restrições e índice |
| `c41f8a2d6e09` | Manutenção sem orçamento: cria `manutencoes.id_veiculo` (preenchido nas manutenções existentes a partir do orçamento delas) e `manutencoes.descricao`, deixa `id_orcamento` aceitar vazio, troca a chave estrangeira do orçamento pela composta com o veículo (com a restrição única `uq_orcamentos_id_id_veiculo` em `orcamentos`), cria o `CHECK` da descrição, o índice `ix_manutencoes_id_veiculo_data` e a tabela `manutencoes_categorias` (com `ON DELETE CASCADE` para a manutenção). O `downgrade` **recusa** descer se houver manutenção sem orçamento, em vez de apagar dados; sem elas, volta ao esquema anterior, com os mesmos nomes |

O `schema.sql` é mantido igual ao resultado das migrações: toda migração nova troca também a versão gravada no fim dele, e o `tests/test_migracoes.py` falha se ela for diferente da última migração. Um banco criado do zero já fica na versão mais recente, enquanto um banco existente recebe `upgrade head`. Toda migração é testada antes em uma cópia do banco (`CREATE DATABASE bdrevisa_teste TEMPLATE bdrevisa_pd`), subindo, descendo e subindo de novo.

O `alembic/env.py` lê a conexão da mesma `DATABASE_URL` do `.env` usada pela API, então o `alembic.ini` continua só com o endereço de exemplo e nenhuma senha vai para o repositório.

**Atenção:** desde a `b7e3c1d9a5f2`, o model descreve todas as tabelas, e o `alembic check` não propõe mais apagar nenhuma. Ainda propõe apagar índices e comentários e refazer as chaves estrangeiras, porque o model não descreve índices, comentários nem `DEFERRABLE`. Por isso as migrações continuam escritas à mão, e uma gerada pelo `--autogenerate` precisa ser revisada antes de rodar.

Com o servidor rodando, a documentação interativa da API fica em `http://127.0.0.1:8000/docs`.

| Rota | Autenticação | Descrição |
|---|---|---|
| `GET /` | não | Verifica se a API está no ar |
| `GET /categorias` | não | Lista o catálogo de categorias de itens (id, nome, grupo e intervalos de troca), ordenado por nome (200) |
| `POST /usuarios` | não | Cadastra um usuário (201); 429 acima de 5 tentativas por hora do mesmo IP |
| `POST /login` | não | Troca e-mail e senha por um token de acesso e um de renovação (200); 429 depois de 5 falhas no mesmo e-mail |
| `POST /login/renovar` | não | Troca o token de renovação por um par novo (200); o antigo deixa de valer; 401 se a sessão estiver fechada; 429 depois de 20 falhas do mesmo IP em 15 minutos |
| `POST /logout` | **token** | Fecha a sessão do token (204); o token de acesso e o de renovação dela deixam de valer na hora |
| `GET /usuarios/me` | **token** | Devolve a conta do usuário logado: `id`, `nome` e `email` (200) |
| `POST /oficinas` | **token** | Cadastra uma oficina do usuário logado (201) |
| `GET /oficinas` | **token** | Lista as oficinas do usuário logado em ordem alfabética, paginada (200; lista vazia se não houver) |
| `GET /veiculos` | **token** | Lista os veículos do usuário logado, na ordem de cadastro, paginada (200; lista vazia se não houver) |
| `GET /veiculos/{veiculo_id}` | **token** | Busca um veículo do usuário logado pelo identificador |
| `GET /veiculos/placa/{veiculo_placa}` | **token** | Busca veículos do usuário logado pela placa (até 10 caracteres; aceita minúsculas e espaços nas pontas) |
| `POST /veiculos` | **token** | Cadastra um veículo para o usuário logado (201) |
| `PATCH /veiculos/{veiculo_id}` | **token** | Altera só os campos enviados (200) |
| `DELETE /veiculos/{veiculo_id}` | **token** | Apaga um veículo (204); 409 se tiver orçamentos |
| `POST /veiculos/{veiculo_id}/orcamentos` | **token** | Registra um orçamento no veículo do usuário logado, com uma oficina dele; nasce `PENDENTE` (201) |
| `GET /veiculos/{veiculo_id}/orcamentos` | **token** | Lista os orçamentos do veículo com o total de cada um, do mais recente para o mais antigo, paginada (200; lista vazia se não houver) |
| `GET /veiculos/{veiculo_id}/orcamentos/{orcamento_id}` | **token** | Devolve o orçamento com os itens, o subtotal de cada um e o total (200) |
| `POST /veiculos/{veiculo_id}/orcamentos/{orcamento_id}/itens` | **token** | Acrescenta um item a um orçamento `PENDENTE` (201); 409 se o orçamento não estiver pendente |
| `PATCH /veiculos/{veiculo_id}/orcamentos/{orcamento_id}` | **token** | Corrige a oficina, a data ou o km de um orçamento `PENDENTE`, e/ou aprova ou recusa (200); 409 se já tiver sido decidido ou se for aprovação sem itens |
| `DELETE /veiculos/{veiculo_id}/orcamentos/{orcamento_id}` | **token** | Apaga um orçamento `PENDENTE` e os itens dele (204); 409 se já tiver sido decidido |
| `PATCH /veiculos/{veiculo_id}/orcamentos/{orcamento_id}/itens/{item_id}` | **token** | Corrige só os campos enviados de um item de orçamento `PENDENTE` (200, com o subtotal novo); 409 se o orçamento já tiver sido decidido |
| `DELETE /veiculos/{veiculo_id}/orcamentos/{orcamento_id}/itens/{item_id}` | **token** | Apaga um item de orçamento `PENDENTE` (204); 409 se o orçamento já tiver sido decidido |
| `GET /veiculos/{veiculo_id}/orcamentos/{orcamento_id}/alertas` | **token** | Lista os alertas do orçamento, calculados na hora (200; lista vazia se não houver) |
| `POST /veiculos/{veiculo_id}/orcamentos/{orcamento_id}/manutencao` | **token** | Registra a manutenção feita a partir de um orçamento `APROVADO` (201); 409 se o orçamento não estiver aprovado ou já tiver manutenção |
| `POST /veiculos/{veiculo_id}/manutencoes` | **token** | Lança uma manutenção sem orçamento (serviço feito antes de usar o app): data, km, tipo, descrição e de 1 a 20 categorias trocadas (201) |
| `DELETE /veiculos/{veiculo_id}/manutencoes/{manutencao_id}` | **token** | Apaga uma manutenção, com ou sem orçamento (204); para corrigir, apague e lance de novo |
| `GET /veiculos/{veiculo_id}/manutencoes` | **token** | Lista o histórico de manutenções do veículo (com e sem orçamento), da mais recente para a mais antiga, paginada (200; lista vazia se não houver) |

Os erros 401, 404 e 409 de cada rota constam no `/openapi.json`, com o corpo `{"detail": "..."}` (schema `ErroResposta`); o 422 já constava.

O token vai no cabeçalho `Authorization: Bearer <token>`. No `/docs`, faça o `POST /login`, copie o `access_token`, clique em **Authorize** e cole só o token (sem a palavra `Bearer`): o Swagger passa a enviá-lo nas rotas protegidas.

### Cadastro e login

Fluxo: `POST /usuarios` cria a conta, `POST /login` abre uma sessão e devolve dois tokens, e as rotas de veículos exigem o token de acesso. Quando ele vence, `POST /login/renovar` troca o token de renovação por um par novo; `POST /logout` fecha a sessão.

Exemplo de `POST /usuarios`:

```json
{"nome": "Maria Souza", "email": "maria@email.com", "senha": "senhaSegura123"}
```

Resposta (201), sem a senha e sem o hash:

```json
{"id": 9, "nome": "Maria Souza", "email": "maria@email.com"}
```

Exemplo de `POST /login` e a resposta (200):

```json
{"email": "maria@email.com", "senha": "senhaSegura123"}
```

```json
{"access_token": "<token JWT>", "refresh_token": "<43 caracteres>", "token_type": "bearer", "expires_in": 900}
```

Respostas observadas:

| Requisição | Status | Resultado |
|---|---|---|
| `POST /usuarios` válido | 201 | usuário criado; e-mail gravado em minúsculas e sem espaços nas pontas |
| `POST /usuarios` com e-mail já cadastrado | 409 | `E-mail já cadastrado.` |
| `POST /usuarios` com senha de 7 caracteres, e-mail inválido ou campo extra | 422 | erro de validação |
| `POST /login` correto | 200 | token de acesso e token de renovação; abre uma sessão |
| `POST /login` com e-mail em maiúsculas | 200 | o e-mail é normalizado igual ao cadastro |
| `POST /login` com senha errada | 401 | `E-mail ou senha incorretos.` |
| `POST /login` com e-mail inexistente | 401 | **a mesma** resposta, com o mesmo status e a mesma mensagem |
| `POST /login` com senha de 129 caracteres ou campo extra | 422 | erro de validação |
| Rota de veículo sem token, com `Bearer` vazio ou com outro esquema (`Basic`) | 401 | `Not authenticated` |
| Rota de veículo com token inválido, adulterado, expirado ou de sessão fechada | 401 | `Token inválido.` |
| Veículo de outro usuário (leitura, alteração ou exclusão) | 404 | `Veículo não encontrado.`, idêntico ao de um veículo que não existe |

Decisões:

- **Senha nunca é guardada:** o banco guarda só o hash **argon2id** (com salt, lento de propósito). A resposta nunca devolve a senha nem o hash. `argon2.verify` levanta exceção quando a senha não confere; ela é tratada e vira `False`.
- **Mensagem única no login:** e-mail inexistente e senha errada devolvem o mesmo 401 com a mesma mensagem, para o atacante não descobrir quais e-mails existem.
- **Tempo igual nos dois casos:** com e-mail inexistente, a API confere a senha contra um hash falso (argon2 de verdade, gerado uma vez na inicialização), então a resposta leva o mesmo tempo. Medido: 0,063 s com senha errada contra 0,060 s com e-mail inexistente.
- **Cadastro revela e-mail repetido (409):** decisão de produto, porque o usuário precisa saber que já tem conta. O custo é que um atacante pode testar quais e-mails existem pelo cadastro; a mitigação é o limite de tentativas por IP (ver [Limite de tentativas](#limite-de-tentativas)).
- **POST para o login:** as credenciais vão no corpo, e não na URL, que fica registrada em logs.
- **Token JWT (HS256, 15 minutos):** o `sub` é o id do usuário em texto, o `sid` é o id da sessão (número), `exp`, `sub` e `sid` são obrigatórios e a leitura só aceita o algoritmo esperado (bloqueia o ataque `alg: none`). O segredo vem do `.env`.
- **Dependência `sessao_atual`:** lê o token, valida, e **consulta o banco** para confirmar que a sessão do `sid` é do usuário do `sub` (os dois no `WHERE`) e continua aberta. Logout, sessão vencida ou usuário apagado (as sessões vão junto, por `ON DELETE CASCADE`) derrubam o token na hora. Token ausente, adulterado, expirado, sem `exp`, sem `sid`, com outro segredo, com `sub` que não é número, com a sessão de outro usuário ou de sessão fechada: todos devolvem o mesmo 401.
- **Dono do veículo vem do token:** `id_usuario` não existe mais no corpo (enviá-lo dá 422). Toda consulta de veículo filtra pelo dono **dentro do `WHERE`**, então o veículo alheio simplesmente não existe para quem pergunta. O erro é 404 e não 403, para não confirmar que o veículo existe.

### Sessão: renovação e logout

Cada `POST /login` abre uma **sessão** (tabela `sessoes`) e devolve dois tokens:

- **Token de acesso** (`access_token`): JWT de 15 minutos (`expires_in: 900`), que vai em toda rota com token. Ele leva o id da sessão (`sid`); por isso o logout derruba até ele na hora.
- **Token de renovação** (`refresh_token`): 43 caracteres sorteados (256 bits). Serve só para `POST /login/renovar`, que devolve um par novo e **gasta** o antigo (rotação). O banco guarda só o hash SHA-256 (`tokens_renovacao`); quem ler o banco não consegue usar o token.

Exemplo de `POST /login/renovar` (a resposta tem o mesmo formato da do login):

```json
{"refresh_token": "<o refresh_token recebido por último>"}
```

Respostas observadas:

| Requisição | Status | Resultado |
|---|---|---|
| Renovação com o último token recebido | 200 | par novo; o token usado deixa de valer; a sessão ganha mais 30 dias sem uso |
| Renovação com um token **já usado** | 401 | `Sessão inválida.`, e a **sessão inteira** fecha: o token novo e o token de acesso dela também param |
| Token desconhecido, de sessão fechada (logout, vencida, limite de sessões) ou de usuário apagado | 401 | **a mesma** resposta `Sessão inválida.` |
| Token fora do formato (tamanho, caractere, byte nulo), corpo vazio ou campo extra | 422 | erro de validação; nada muda no banco |
| Tentativa depois de 20 falhas do mesmo IP em 15 minutos | 429 | `Retry-After`; renovações que dão certo não contam |
| `POST /logout` com o token de acesso | 204 | a sessão fecha; as outras sessões da mesma conta continuam |
| `POST /logout` de novo, ou sem token, ou com token forjado | 401 | nada muda |

Regras da sessão:

- **Prazos:** a sessão fecha depois de **30 dias sem uso** (cada renovação empurra o prazo) e, de qualquer jeito, **90 dias** depois do login. Depois disso, só com a senha.
- **Reuso fecha tudo:** se alguém copiou o token de renovação e usou primeiro, a renovação do dono vai usar um token já gasto; a API entende como cópia e fecha a sessão dos dois. O dono entra de novo com a senha; quem copiou perde o acesso.
- **Até 10 sessões por conta:** o 11º login fecha a sessão aberta há mais tempo, mesmo que ela esteja em uso todo dia (conta a data do login, não a do último uso). A cada login, as sessões fechadas e vencidas da conta são apagadas.
- **Renovação com trava de linha:** a renovação trava a linha da sessão antes de ler o token. Duas renovações com o mesmo token ao mesmo tempo não geram dois pares: a segunda espera a primeira e cai no caso de reuso. A trava segue a mesma ordem do login (sessão antes do token), para os dois não ficarem esperando um pelo outro (deadlock).
- **Respostas com token** (login e renovação) saem com `Cache-Control: no-store`, para nenhum cache guardar os tokens.

**Para o app (Expo):**

- **Renovar uma vez por vez (fila única).** Duas renovações ao mesmo tempo com o mesmo token contam como reuso e **derrubam a sessão** (decisão D3, sem tolerância). Se várias telas receberem 401 juntas, uma só renova e as outras esperam o resultado e repetem o pedido com o token novo.
- Guardar sempre o **último** `refresh_token` recebido (no armazenamento seguro do aparelho, como o `expo-secure-store`), e trocá-lo antes de qualquer outro pedido.
- **Não repetir sozinho uma renovação que ficou sem resposta** (queda de rede, app fechado no meio). A API pode ter trocado o token antes de a resposta chegar; repetir com o token antigo conta como reuso e fecha a sessão. Nada de repetição automática (estilo `axios-retry`) nessa rota: sem resposta, a sessão é tratada como perdida e o app pede a senha.
- Renovar quando o token de acesso vencer (401 em rota com token ou `expires_in` passado). `Sessão inválida.` na renovação manda para a tela de login.
- **429 na renovação não gasta o token:** esperar o `Retry-After` e repetir com o **mesmo** token, sem mandar para o login. O limite é por IP; numa rede móvel com IP compartilhado, outros aparelhos podem ter gastado as tentativas.
- **422 na renovação é erro do app** (token fora do formato), não do usuário.
- **Logout:** chamar `POST /logout` com o token de acesso. Se der 401 porque o token de acesso venceu, renovar e repetir o logout com o token novo; só então apagar os dois tokens do aparelho. Se a renovação também falhar, a sessão já está fechada no servidor. Apagar os tokens sem fechar a sessão deixa ela aberta por até 30 dias para quem tiver uma cópia do token de renovação.

### Excluir a conta

`DELETE /usuarios/me`, com o token de acesso e a senha no corpo, apaga a conta e **tudo o que ela tem**: veículos, oficinas, orçamentos, itens, manutenções (com e sem orçamento) e sessões. A exclusão é imediata e definitiva (decisão D4): não há prazo de arrependimento nem como desfazer pela API.

```json
{"senha": "senhaSegura123"}
```

Respostas observadas:

| Requisição | Status | Resultado |
|---|---|---|
| Token válido e senha certa | 204 | conta e dados apagados numa transação só; todo token da conta (de qualquer sessão) para na hora; o e-mail fica livre para um cadastro novo |
| Senha errada | 403 | `Senha incorreta.`; nada é apagado. É 403, e não 401, para o app não confundir com token vencido |
| Sexta tentativa em 15 minutos na mesma conta | 429 | `Retry-After`; a senha nem é conferida, e nem a certa passa durante o bloqueio |
| Sem token, token forjado, de sessão fechada ou de conta já apagada | 401 | `Token inválido.` (ou `Not authenticated` sem o cabeçalho) |
| Corpo vazio, senha nula, número, senha acima de 128 caracteres ou campo extra | 422 | erro de validação, sem ecoar a senha |
| Falha do banco no meio da exclusão | 409 | `Não foi possível apagar a conta agora. Tente de novo.`; nada é apagado |

Decisões:

- **Senha de novo, mesmo com token:** um token copiado (celular destravado, aparelho compartilhado) não basta para destruir a conta.
- **Limite por conta, não por IP:** 5 tentativas a cada 15 minutos para cada conta (decisão D3). Quem roubou o token não consegue testar senhas em volume por essa rota.
- **Tudo numa transação, com trava de linha:** a exclusão trava o usuário, os veículos e os orçamentos dele (`SELECT ... FOR UPDATE`) antes de apagar. Um cadastro de veículo, orçamento ou item da mesma conta que chegue no meio espera a exclusão terminar e depois recebe 404 ou 422, em vez de deixar um registro órfão ou derrubar a exclusão.
- **Login durante a exclusão:** se a senha conferiu no exato momento em que a conta estava sendo apagada, o login responde 401, e não 500.
- **Sem migração:** a ordem de exclusão (manutenções e itens antes dos orçamentos, orçamentos antes dos veículos) fica na rota; as chaves estrangeiras continuam sem `ON DELETE CASCADE`, então apagar um veículo com orçamento pela rota de veículos continua dando 409. Só as sessões e os tokens de renovação vão por cascata, como já era.
- **Criar orçamento trava o veículo primeiro:** a consulta do veículo usa `FOR KEY SHARE`, para a ordem das travas (veículo, depois oficina) ser sempre a mesma da exclusão e as duas não ficarem esperando uma pela outra.

**Para o app.** Peça a senha numa tela de confirmação. No 204, apague os dois tokens do aparelho e volte para a tela inicial. No 403, mostre "senha incorreta" sem deslogar; no 401, siga o fluxo normal de renovação e repita.

### Limite de tentativas

Login e cadastro contam as tentativas e respondem **429** com o cabeçalho `Retry-After` (segundos até liberar) quando o limite estoura.

| Rota | O que conta | Limite |
|---|---|---|
| `POST /login` | falhas por e-mail | 5 a cada 15 minutos |
| `POST /login` | falhas por IP | 20 a cada 15 minutos |
| `POST /usuarios` | toda tentativa por IP | 5 por hora |
| `DELETE /usuarios/me` | toda tentativa por conta | 5 a cada 15 minutos |

```
pedido → tentar (checa e registra na mesma trava) → bloqueado: 429, sem conferir a senha
                                                  → liberado: login normal → sucesso: zera o e-mail e devolve a tentativa do IP
```

A regra é uma função pura em `api/regras.py` (`tentativas_recentes` e `espera_em_segundos`); o `api/limite.py` guarda os momentos em memória, atrás de uma trava.

Decisões:

- **O 429 vem antes do argon2:** a requisição bloqueada não gasta hash. Nem a senha certa passa durante o bloqueio, senão o atacante saberia que acertou.
- **E-mail inexistente bloqueia igual:** a falha é contada para qualquer e-mail. Se só contasse para contas que existem, o 429 revelaria quais existem.
- **Tentativa bloqueada não conta:** quem insiste durante o bloqueio não o renova; ele acaba 15 minutos depois da falha mais antiga.
- **Sucesso zera o e-mail, não o IP:** se zerasse o IP, quem tem uma conta válida intercalaria o próprio login para testar uma senha comum em contas alheias sem parar (*password spraying*). O login certo só devolve a própria tentativa.
- **Checar e registrar na mesma trava:** a primeira versão checava, conferia a senha e só então registrava a falha. Trinta logins simultâneos passavam todos pela checagem (30 respostas 401, nenhum 429). É a mesma corrida (TOCTOU) da aprovação de orçamento. Hoje a tentativa é registrada na entrada: a mesma rajada dá 5 respostas 401 e 25 respostas 429.
- **No máximo 2 hashes ao mesmo tempo:** cada argon2 usa cerca de 64 MiB. A rajada de 30 levava o processo a cerca de 2 GB; com o semáforo (`vagas_hash`), o pico medido foi de 219 MB.
- **IP atrás de proxy:** por padrão o limite usa o endereço da conexão e ignora `X-Forwarded-For`, que o cliente pode forjar. Em hospedagem com proxy, todos os clientes chegam com o IP do proxy; aí a variável `PROXIES_CONFIAVEIS` diz quantos proxies de confiança existem, e a função pura `ip_do_pedido` conta essa quantidade **a partir do fim** do cabeçalho. O começo da lista é escrito por quem manda o pedido; o fim é anotado pelos proxies. Com o cabeçalho ausente ou mais curto que o esperado, vale o IP da conexão.

### Como a API acessa o banco

As rotas não escrevem SQL à mão. Cada peça tem um papel:

| Arquivo | Papel |
|---|---|
| `api/database.py` | Cria a conexão (`engine`) a partir da `DATABASE_URL` |
| `api/config.py` | Lê o `JWT_SECRET` do `.env` e valida o tamanho; define algoritmo e expiração do token |
| `api/seguranca.py` | Hash e verificação de senha (argon2) e criação e leitura do token (JWT) |
| `api/enums.py` | Valores aceitos, compartilhados pelo model e pelo schema: `TipoCombustivelEnum`, `GrupoItemEnum`, `StatusOrcamentoEnum` e `TipoItemEnum` |
| `api/regras.py` | Regras de negócio puras, usadas pelo schema e pela rota: `ano_valido`, `combustivel_valido`, `emissao_valida`, `calcular_subtotal`, `calcular_total`, `transicao_valida` e `inicio_janela` |
| `api/comparacao.py` | Regras puras da comparação com a comunidade: `referencia_comunidade` (mediana, um valor por usuário, mínimo de usuários), `diferenca_percentual` e `gerar_comparacao` |
| `api/models.py` | Models `Usuario`, `Veiculo`, `Oficina`, `CategoriaItem`, `Orcamento` e `ItemOrcamento` (SQLAlchemy): as tabelas descritas em Python, inclusive colunas internas e pessoais |
| `api/schemas.py` | Schemas Pydantic: entrada (`VeiculoCriar`, `VeiculoAtualizar`, `UsuarioCriar`, `LoginEntrada`, `OrcamentoCriar`, `ItemOrcamentoCriar`, `OrcamentoAtualizar`, `ItemOrcamentoAtualizar`) e resposta (`VeiculoResposta`, `UsuarioResposta`, `TokenResposta`, `OrcamentoResposta`, `OrcamentoDetalheResposta`, `ItemOrcamentoResposta`) |
| `api/main.py` | Rotas, as dependências `sessao_atual` e `usuario_atual` e a busca `buscar_orcamento_do_usuario` |

```
banco → model → rota → schema de resposta → JSON
```

O model tem `placa`, `id_usuario` e `senha_hash` porque representa a tabela; o schema de resposta não tem, então esses campos são descartados antes da resposta, mesmo que a consulta os traga.

Segurança das consultas:

- **Validação de entrada:** a placa é limitada a 10 caracteres com `Path(max_length=10)`. Uma entrada maior recebe 422 antes de qualquer acesso ao banco.
- **Parâmetros automáticos:** as consultas são montadas com `select(...).where(...)`, e o SQLAlchemy envia os valores como parâmetros, separados do comando, o que impede SQL Injection.
- **Lista branca na resposta:** o `response_model` só deixa sair os campos do schema. Dados internos (`id_usuario`, `senha_hash`) e pessoais (`placa`) nunca chegam ao cliente.
- **Erros genéricos:** a resposta de erro não revela detalhes do banco; o log do servidor (`api/registros.py`) registra a rota, o tipo do erro e o nome da restrição violada, nunca os parâmetros da consulta.

As camadas são complementares (defesa em profundidade): o limite de tamanho barra entradas absurdas, mas não é a proteção contra SQL Injection. Um ataque curto como `'OR 1=1--` cabe em 10 caracteres e chega ao banco, onde o parâmetro o transforma em uma busca inofensiva (404).

Respostas de `GET /veiculos/{veiculo_id}` (com o token do dono do veículo e os dados do `seed.sql`):

| Requisição | Status | Resposta |
|---|---|---|
| `/veiculos/1` | 200 | `{"id":1,"marca":"Volkswagen","modelo":"Gol","motor":"MPI","combustivel":"FLEX","cilindrada":"1.0","turbo":false,"ano_fabricacao":2018,"ano_modelo":2018,"km_atual":98000}` |
| `/veiculos/7` | 200 | `{"id":7,"marca":"BYD","modelo":"Dolphin","motor":null,"combustivel":"ELETRICO","cilindrada":null,"turbo":false,"ano_fabricacao":2024,"ano_modelo":2024,"km_atual":15000}` |
| `/veiculos/99999` | 404 | `{"detail":"Veículo não encontrado."}` |
| `/veiculos/1` com o token de **outro** usuário | 404 | a mesma resposta acima |
| `/veiculos/abc` | 422 | Erro de validação: o identificador precisa ser um número inteiro |

Respostas de `GET /veiculos/placa/{veiculo_placa}` (com o token do dono):

| Requisição | Status | Resposta |
|---|---|---|
| `/veiculos/placa/QWE1A23` | 200 | `[{"id":1,"marca":"Volkswagen","modelo":"Gol","motor":"MPI","combustivel":"FLEX","cilindrada":"1.0","turbo":false,"ano_fabricacao":2018,"ano_modelo":2018,"km_atual":98000}]` |
| `/veiculos/placa/qwe1a23` | 200 | Mesmo resultado: a placa é normalizada com `strip().upper()` antes da consulta |
| `/veiculos/placa/AAA0000` | 404 | `{"detail":"Veículo não encontrado."}` |
| `/veiculos/placa/AAAAAAAAAAA` | 422 | Erro de validação `string_too_long`: a placa tem no máximo 10 caracteres, igual ao `varchar(10)` do banco |

Como a placa não é única no banco, a rota devolve uma lista.

Sobre os campos da resposta:

- `combustivel` só assume um dos seis valores do enum, que aparecem documentados em `/docs`.
- `cilindrada` vem como texto (`"1.0"`), e não como número. Ela é um `Decimal`, e o JSON transformaria um número em ponto flutuante no cliente, com risco de perder precisão; como texto, o valor chega exato. É `null` em veículos elétricos.

### Cadastro, alteração e exclusão de veículos

Com a escrita, o cliente passa a mandar dados para o banco. Por isso a entrada tem schemas próprios, separados do de resposta:

| Schema | Uso | Regras |
|---|---|---|
| `VeiculoCriar` | corpo do `POST` | todos os campos obrigatórios do banco exigidos; `extra = 'forbid'` |
| `VeiculoAtualizar` | corpo do `PATCH` | todos os campos opcionais (padrão `None`); `extra = 'forbid'` |
| `VeiculoResposta` | resposta das rotas | lista branca: sem `placa`, `id_usuario` e `criado_em` |

Exemplo de `POST /veiculos` (com o cabeçalho `Authorization`):

```json
{"marca": "Fiat", "modelo": "Argo", "motor": "Firefly", "placa": " abc1d23 ",
 "combustivel": "FLEX", "cilindrada": "1.3", "turbo": false,
 "ano_fabricacao": 2021, "ano_modelo": 2022, "km_atual": 30000}
```

Resposta (201), com `id` gerado pelo banco e sem `placa`:

```json
{"id": 9, "marca": "Fiat", "modelo": "Argo", "motor": "Firefly", "combustivel": "FLEX", "cilindrada": "1.3", "turbo": false, "ano_fabricacao": 2021, "ano_modelo": 2022, "km_atual": 30000}
```

Respostas observadas:

| Requisição | Status | Resultado |
|---|---|---|
| `POST` válido | 201 | veículo criado para o usuário logado; placa gravada como `ABC1D23` (`strip().upper()`) |
| `POST` sem token | 401 | `Not authenticated` |
| `POST` com `id`, `id_usuario` ou `criado_em` | 422 | `extra_forbidden` (mass assignment barrado) |
| `POST` com `km_atual: -1` | 422 | `greater_than_equal` |
| `POST` elétrico com cilindrada | 422 | "Veículo elétrico não tem cilindrada." |
| `POST` com `ano_fabricacao 2022` e `ano_modelo 2024` | 422 | o ano do modelo é igual ao de fabricação ou no máximo 1 a mais |
| `PATCH {"km_atual": 105000}` | 200 | só o km muda |
| `PATCH {}` | 200 | nada muda |
| `PATCH {"marca": null}` | 422 | campo obrigatório no banco não aceita `null` |
| `PATCH {"motor": null}` / `{"cilindrada": null}` | 200 | campos opcionais aceitam `null` |
| `PATCH {"combustivel": "ELETRICO"}` em veículo com cilindrada | 422 | "Veículo elétrico não tem cilindrada." |
| `PATCH {"ano_modelo": 2025}` em veículo de 2018 | 422 | regra dos anos checada sobre os valores finais; nada é gravado |
| `PATCH {"id_usuario": 5}` | 422 | o dono não muda por PATCH |
| `PATCH` ou `DELETE` em id inexistente ou de outro usuário | 404 | `Veículo não encontrado.` |
| `DELETE` de veículo sem orçamentos | 204 | apagado; o `GET` seguinte dá 404 |
| `DELETE /veiculos/1` pelo dono (tem orçamentos ou manutenções) | 409 | `Veículo possui orçamentos ou manutenções vinculados. Não é possível apagar o veículo.` |

Decisões:

- **Entrada separada da resposta:** o cliente não escolhe `id`, `id_usuario` nem `criado_em`. O `id_usuario` vem do token.
- **`forbid` na entrada:** campo desconhecido gera erro 422 em vez de ser ignorado em silêncio. O `forbid` só vale onde chega dado de fora; a resposta é montada pelo servidor.
- **`PATCH` com `exclude_unset=True`:** aplica só o que o cliente enviou. O padrão `None` do schema nunca chega ao banco. Campos obrigatórios no banco recusam `null` enviado, mas podem ser omitidos.
- **Regras entre campos em um lugar só:** a regra dos anos e a do elétrico sem cilindrada ficam em `api/regras.py`. O schema (`POST`) e a rota (`PATCH`, sobre os valores finais do veículo, porque o schema só enxerga o corpo) chamam as mesmas funções.
- **Limites espelham as colunas:** além dos mínimos, o schema impõe máximos (`km_atual` até 6.000.000; `cilindrada` com `max_digits=3`, `decimal_places=1`, sem infinito nem `NaN`; textos com o tamanho do `varchar`), para o erro do cliente virar 422 e não 500.
- **Placa normalizada na gravação:** `strip().upper()`, igual à busca. Aceita `null`, e a placa não é única.
- **Erros do banco:** `IntegrityError` no `commit` gera `rollback` e resposta genérica (422 no cadastro e na alteração, 409 na exclusão). O detalhe vai só para o terminal.
- **Exclusão bloqueada com vínculos:** a chave estrangeira não tem `ON DELETE`, então o banco impede apagar veículo com orçamentos. Foi mantido assim de propósito para não destruir histórico.

### Oficinas e listagens

Cada usuário cadastra as próprias oficinas; a de um usuário não aparece para outro nem pode ser usada no orçamento dele. Por isso o `catalogo.sql` não traz oficinas.

| Schema | Uso | Regras |
|---|---|---|
| `OficinaCriar` | corpo do `POST /oficinas` | `nome` de 2 a 120 caracteres (obrigatório); `cidade` de 2 a 80; `telefone` de 8 a 20, só dígitos, espaço, parênteses, `+` e `-`; espaços nas pontas são aparados; `extra = 'forbid'` |
| `OficinaResposta` | resposta do `POST` e itens do `GET` | lista branca: `id`, `nome`, `cidade`, `telefone`; sem `id_usuario` e `criado_em` |

Exemplo de `POST /oficinas` (com o cabeçalho `Authorization`):

```json
{"nome": "Auto Center Primavera", "cidade": "Campinas", "telefone": "(19) 3201-1001"}
```

Resposta (201):

```json
{"id": 16, "nome": "Auto Center Primavera", "cidade": "Campinas", "telefone": "(19) 3201-1001"}
```

| Requisição | Status | Resultado |
|---|---|---|
| `POST /oficinas` válido | 201 | oficina gravada com o dono vindo do token |
| `POST /oficinas` com `id`, `id_usuario` ou `criado_em` | 422 | `extra_forbidden`: o dono não é escolhido pelo cliente |
| `POST /oficinas` com nome vazio ou só com espaços, telefone com letras, campos acima do tamanho ou byte nulo | 422 | nada é gravado |
| `GET /oficinas` | 200 | só as oficinas do usuário, em ordem alfabética (`und-x-icu`, `Ábaco` antes de `auto`); usuário sem oficina recebe lista vazia |
| `GET /veiculos` | 200 | só os veículos do usuário, na ordem de cadastro |
| `GET /usuarios/me` | 200 | `id`, `nome` e `email` do dono do token; sem hash de senha |
| qualquer uma delas sem token ou com token forjado | 401 | nada é gravado |

### Paginação das listagens

As quatro listas (`GET /veiculos`, `GET /oficinas`, `GET /veiculos/{veiculo_id}/orcamentos` e `GET /veiculos/{veiculo_id}/manutencoes`) devolvem uma página por vez. A resposta continua sendo uma lista; os dois parâmetros vão na URL:

| Parâmetro | Padrão | Faixa | O que faz |
|---|---|---|---|
| `limite` | 50 | 1 a 100 | quantos itens devolver |
| `deslocamento` | 0 | 0 a 10 000 | quantos itens pular antes da página |

Exemplo: `GET /veiculos?limite=20&deslocamento=40` devolve do 41º ao 60º veículo. Fora da faixa, texto, `true`, número com casas decimais (`1.5`), `Infinity` ou byte nulo dão 422 sem ecoar o valor; `1.0` e espaços nas pontas são aceitos e lidos como inteiro. Se o parâmetro vier repetido, vale o último, também validado. A ordem é a mesma de antes (com desempate pelo `id`), então páginas seguidas não repetem nem pulam itens enquanto a lista não muda.

**Para o app.** Peça a próxima página com `deslocamento` somado ao `limite` e pare quando a resposta trouxer menos itens que o `limite` (lista vazia inclusive). Se o usuário cadastrar ou apagar algo no meio da rolagem, recarregue a lista do começo.

Na lista de orçamentos, a página é cortada nos orçamentos **antes** de somar os itens: um orçamento com 30 itens ocupa uma vaga, e o total de cada um é igual ao do detalhe.

**Oficinas antigas, sem dono.** As oficinas que existiam antes da migração `8cc678661fb5` (as 5 fictícias do antigo catálogo) ficaram com `id_usuario` vazio. Elas não aparecem em nenhuma lista e não servem para orçamento novo (422). Os orçamentos que já apontavam para elas continuam válidos e legíveis.

### Orçamentos e itens

O orçamento não tem `id_usuario`: o dono vem do veículo (`orçamento → veículo → usuário`). Por isso toda consulta de orçamento junta as duas tabelas e confere o dono **dentro do `WHERE`**, com três condições juntas: o id do orçamento, o id do veículo da URL e o dono do veículo.

```
token → id do usuário → o orçamento existe, é do veículo da URL e o veículo é do usuário? → só então lê ou grava
```

| Schema | Uso | Regras |
|---|---|---|
| `OrcamentoCriar` | corpo do `POST` de orçamento | `id_oficina` > 0 (e de uma oficina do próprio usuário, conferido na rota); `data_emissao` não pode ser futura; `km` de 0 a 6.000.000; `extra = 'forbid'` |
| `ItemOrcamentoCriar` | corpo do `POST` de item | `descricao` de 1 a 255 caracteres (sem espaços nas pontas); `quantidade` > 0; `valor_unitario` ≥ 0; ambos até 10 dígitos com 2 decimais, sem infinito nem `NaN`; `extra = 'forbid'` |
| `OrcamentoAtualizar` | corpo do `PATCH` de orçamento | `id_oficina`, `data_emissao`, `km` e `status`, todos opcionais, com as mesmas regras do `POST`; pelo menos um; `status` só `APROVADO` ou `RECUSADO` (`Literal`); valor `null` dá 422; `extra = 'forbid'` |
| `ItemOrcamentoAtualizar` | corpo do `PATCH` de item | os campos do `POST` de item, todos opcionais, com as mesmas regras; pelo menos um; `null` dá 422; `extra = 'forbid'` |
| `OrcamentoResposta` | resposta do `POST` e do `PATCH` de orçamento | lista branca: sem `criado_em`, `arquivo_url` e `texto_extraido` |
| `ItemOrcamentoResposta` | cada item nas respostas | inclui o `subtotal`; sem `id_orcamento` |
| `OrcamentoDetalheResposta` | resposta do `GET` de um orçamento | o orçamento, mais `itens` e `total` |
| `OrcamentoResumoResposta` | cada orçamento do `GET` da lista | o orçamento, mais `total` (sem os itens) |

Exemplo de `POST /veiculos/9/orcamentos` (com o cabeçalho `Authorization`; a oficina 16 é a criada no exemplo de `POST /oficinas`):

```json
{"id_oficina": 16, "data_emissao": "2026-10-20", "km": 31000}
```

Resposta (201): o status nasce `PENDENTE` e não é escolhido pelo cliente.

```json
{"id": 15, "id_veiculo": 9, "id_oficina": 16, "data_emissao": "2026-10-20", "km": 31000, "status": "PENDENTE"}
```

Exemplo de `POST /veiculos/9/orcamentos/15/itens`:

```json
{"id_categoria": 10, "descricao": "Pastilha de freio dianteira", "tipo": "PECA", "quantidade": "2.00", "valor_unitario": "10.50"}
```

Resposta (201), com o subtotal calculado pelo servidor:

```json
{"id": 62, "id_categoria": 10, "descricao": "Pastilha de freio dianteira", "tipo": "PECA", "quantidade": "2.00", "valor_unitario": "10.50", "subtotal": "21.00"}
```

Resposta de `GET /veiculos/1/orcamentos/3` (com o token do dono do veículo e os dados do `seed.sql`; o orçamento tem a bomba d'água lançada duas vezes):

```json
{
  "id": 3, "id_veiculo": 1, "id_oficina": 3, "data_emissao": "2026-09-20", "km": 97900, "status": "RECUSADO",
  "itens": [
    {"id": 10, "id_categoria": 13, "descricao": "Kit correia dentada + tensor", "tipo": "PECA", "quantidade": "1.00", "valor_unitario": "690.00", "subtotal": "690.00"},
    {"id": 11, "id_categoria": 17, "descricao": "Bomba d'água", "tipo": "PECA", "quantidade": "1.00", "valor_unitario": "380.00", "subtotal": "380.00"},
    {"id": 12, "id_categoria": 17, "descricao": "Bomba d'água", "tipo": "PECA", "quantidade": "1.00", "valor_unitario": "380.00", "subtotal": "380.00"},
    {"id": 13, "id_categoria": 29, "descricao": "Material diverso", "tipo": "PECA", "quantidade": "1.00", "valor_unitario": "150.00", "subtotal": "150.00"},
    {"id": 14, "id_categoria": 4, "descricao": "Líquido de arrefecimento (litro)", "tipo": "PECA", "quantidade": "3.00", "valor_unitario": "32.00", "subtotal": "96.00"},
    {"id": 15, "id_categoria": 28, "descricao": "Mão de obra correia e bomba d'água", "tipo": "MAO_OBRA", "quantidade": "1.00", "valor_unitario": "450.00", "subtotal": "450.00"}
  ],
  "total": "2146.00"
}
```

Respostas observadas:

| Requisição | Status | Resultado |
|---|---|---|
| `POST` de orçamento válido | 201 | orçamento criado com `status` `PENDENTE`, sem `criado_em` |
| `POST` de orçamento com `km` menor que o `km_atual` do veículo | 201 | permitido: um orçamento antigo é legítimo |
| `POST` de orçamento sem token | 401 | `Not authenticated` |
| `POST` de orçamento em veículo de outro usuário ou inexistente | 404 | `Veículo não encontrado.`, nada é gravado |
| `POST` de orçamento com `id`, `id_veiculo`, `status` ou `criado_em` | 422 | `extra_forbidden` (mass assignment barrado) |
| `POST` de orçamento com `id_oficina` inexistente, de outro usuário ou sem dono | 422 | `Oficina inválida.`, a mesma resposta nos três casos, nada é gravado |
| `POST` de orçamento em veículo alheio com oficina inválida | 404 | o dono do veículo é conferido antes da oficina |
| `GET` da lista pelo dono | 200 | orçamentos do veículo com `total`, do mais recente para o mais antigo; sem orçamento, lista vazia |
| `GET` da lista em veículo de outro usuário ou inexistente | 404 | `Veículo não encontrado.`, a mesma resposta nos dois casos |
| `POST` de orçamento com `km` negativo ou enorme, data futura ou data inválida | 422 | erro de validação |
| `GET` do orçamento pelo dono | 200 | orçamento, itens, subtotais e total |
| `GET` sem token | 401 | `Not authenticated` |
| `GET` por outro usuário, com o veículo do dono | 404 | `Orçamento não encontrado.` |
| `GET` por outro usuário, com **o próprio veículo** e o orçamento do dono | 404 | a mesma resposta |
| `GET` pelo dono com um veículo dele que não é o do orçamento | 404 | a mesma resposta |
| `GET` de ids inexistentes | 404 | a mesma resposta, idêntica nos quatro casos |
| `GET` com `orcamento_id` não numérico | 422 | erro de validação |
| `POST` de item válido | 201 | item criado, com `subtotal` |
| `POST` de item em orçamento alheio, com veículo alheio ou que não combina | 404 | `Orçamento não encontrado.`, nada é gravado |
| `POST` de item em orçamento `APROVADO` ou `RECUSADO` | 409 | `Não é possível alterar este orçamento.` |
| `POST` de item com `id_categoria` inexistente | 422 | `Categoria inválida.` |
| `POST` de item com `id`, `id_orcamento` ou `subtotal` | 422 | `extra_forbidden` |
| `POST` de item com `descricao` vazia, só com espaços ou com 256 caracteres | 422 | erro de validação |
| `POST` de item com `quantidade` 0, negativa, `inf` ou `NaN` | 422 | erro de validação |
| `POST` de item com `valor_unitario` negativo ou com 11 dígitos | 422 | erro de validação |
| `POST` de item com `valor_unitario` 0 | 201 | permitido: o banco aceita e o alerta `VALOR_ZERADO` existe para esse caso |

Decisões:

- **Dono pela junção, no `WHERE`:** o orçamento alheio simplesmente não existe para quem pergunta. O erro é 404 e não 403, para não confirmar que ele existe.
- **Os dois ids da URL precisam casar:** um usuário que passa o **próprio** `veiculo_id` com o `orcamento_id` de outro também recebe 404. Checar só o veículo abriria essa brecha.
- **Mesma resposta nos quatro 404:** orçamento alheio, veículo alheio, ids que não combinam e ids inexistentes devolvem o mesmo status e o mesmo corpo.
- **Ids vêm do objeto validado:** `id_veiculo` e `id_orcamento` gravados são os do veículo e do orçamento que a consulta devolveu, nunca o texto da URL e nunca o corpo.
- **Status não é escolhido pelo cliente:** o orçamento nasce `PENDENTE`. Item só entra em orçamento `PENDENTE`, para o total não mudar depois da decisão do dono (409 com conflito de estado).
- **Total e subtotal calculados pelo servidor:** funções puras em `api/regras.py` (`calcular_subtotal`, `calcular_total`), sem acesso ao banco. O cliente não tem como mandar um total. Os valores usam `Decimal` e saem como texto no JSON (`"2146.00"`).
- **Arredondamento por item:** cada subtotal é arredondado para 2 casas e o total é a soma deles (padrão `ROUND_HALF_EVEN` do Python; ver limitações).
- **`km` menor que o do veículo é permitido,** e a data de emissão não pode ser futura (`emissao_valida`).
- **Oficina tem dono; categoria é catálogo compartilhado.** A oficina é buscada com o id **e o dono no mesmo `WHERE`**; o id gravado é o da oficina devolvida pela consulta. Oficina de outro usuário, sem dono ou inexistente recebem o mesmo 422, para ninguém descobrir se uma oficina alheia existe. A categoria não tem dono e só é conferida pela existência. Nos dois casos o `IntegrityError` no `commit` continua como rede de segurança.
- **Lista com total numa consulta só:** o `GET` da lista junta orçamentos e itens numa consulta (`LEFT JOIN`) e soma os subtotais em Python, com as mesmas `calcular_subtotal` e `calcular_total` do detalhe (o `ROUND` do PostgreSQL arredonda diferente). O número de consultas não cresce com o número de orçamentos; o teste conta as consultas.
- **Limites espelham as colunas:** `descricao` até 255, `quantidade` e `valor_unitario` em `numeric(10,2)`, para o erro do cliente virar 422 e não 500.
- **Busca do dono em um lugar só:** a junção e as três condições ficam na função `buscar_orcamento_do_usuario`, usada por todas as rotas de orçamento. Corrigir ou mudar a regra num lugar vale para todas, e uma rota nova não tem como esquecer uma das condições.

### Aprovar ou recusar orçamento

O orçamento nasce `PENDENTE` e o dono decide uma única vez: `APROVADO` ou `RECUSADO`. Os dois são estados finais.

```
PENDENTE ──→ APROVADO   (precisa ter pelo menos um item)
    └──────→ RECUSADO
```

Exemplo de `PATCH /veiculos/9/orcamentos/15` (com o cabeçalho `Authorization`):

```json
{"status": "APROVADO"}
```

Resposta (200):

```json
{"id": 15, "id_veiculo": 9, "id_oficina": 16, "data_emissao": "2026-10-20", "km": 31000, "status": "APROVADO"}
```

Respostas observadas:

| Requisição | Status | Resultado |
|---|---|---|
| Dono aprova orçamento `PENDENTE` com itens | 200 | `status` `APROVADO`, gravado no banco |
| Dono recusa orçamento `PENDENTE`, com ou sem itens | 200 | `status` `RECUSADO` |
| Aprovar o que já está aprovado, ou mudar a decisão (`APROVADO` ↔ `RECUSADO`) | 409 | `Não é possível alterar este orçamento.`; o status não muda |
| Aprovar orçamento sem itens | 409 | a mesma mensagem; continua `PENDENTE` |
| Item novo em orçamento aprovado | 409 | a mesma mensagem |
| `{"status": "PENDENTE"}`, `"PAGO"`, `"aprovado"` (minúsculo) ou `{}` | 422 | erro de validação |
| `id`, `total` ou `id_veiculo` no corpo | 422 | `extra_forbidden` |
| Sem token | 401 | `Not authenticated` |
| Orçamento alheio, veículo alheio, ids que não combinam ou inexistentes | 404 | `Orçamento não encontrado.`, corpo idêntico nos quatro casos; nada muda |

Decisões:

- **Uma rota `PATCH` com o status no corpo,** em vez de `/aprovar` e `/recusar`: um schema e uma rota. Desde a Fase 5, o mesmo `PATCH` também corrige a oficina, a data e o km (ver [Corrigir ou apagar orçamento e item pendentes](#corrigir-ou-apagar-orçamento-e-item-pendentes)).
- **O schema documenta a verdade:** o campo usa `Literal[APROVADO, RECUSADO]`, então o `/docs` mostra só as duas opções aceitas e `PENDENTE` dá 422 antes de chegar à rota.
- **Regra de transição pura:** `transicao_valida(atual, novo)` em `api/regras.py` só aceita sair de `PENDENTE`. Ela cobre repetir a decisão e reabrir o orçamento numa função só. Com `novo` vazio (correção sem mudar o status), ela exige que o orçamento ainda esteja `PENDENTE`.
- **404 antes do 409:** a rota primeiro confirma que o orçamento é do usuário. Se a regra de estado viesse antes, um intruso que recebesse 409 num orçamento alheio descobriria que ele existe e até que já foi decidido.
- **Aprovar exige item:** aprovar total zero não faz sentido. A existência é conferida com `limit(1)`, sem carregar os itens.
- **Aprovar não cria a manutenção:** a manutenção tem rota própria (ver [Histórico de manutenções](#histórico-de-manutenções)), porque a data e o km do serviço só existem depois que ele é feito.
- **Trava da linha ao decidir:** o `PATCH` de status e o `POST` de item buscam o orçamento com `with_for_update(of=Orcamento)`. Uma segunda requisição sobre o mesmo orçamento espera a primeira gravar e então lê o estado novo (e recebe 409). O `GET` não trava: leitura não espera ninguém. O `of=` limita a trava à linha do orçamento; sem ele, o `join` travaria também a linha do veículo.

### Corrigir ou apagar orçamento e item pendentes

Enquanto o orçamento está `PENDENTE`, o dono pode corrigir o que digitou errado ou apagar o que não queria ter lançado (decisões D1, D3 e D6 da Fase 5). Depois de aprovado ou recusado, o orçamento e os itens não mudam mais.

| Rota | O que faz |
|---|---|
| `PATCH .../orcamentos/{id}` | corrige `id_oficina`, `data_emissao` e `km` (só os enviados); pode trazer `status` junto, para corrigir e decidir na mesma requisição |
| `DELETE .../orcamentos/{id}` | apaga o orçamento e os itens dele |
| `PATCH .../orcamentos/{id}/itens/{id_item}` | corrige só os campos enviados do item; a resposta traz o subtotal novo |
| `DELETE .../orcamentos/{id}/itens/{id_item}` | apaga o item |

Exemplo de `PATCH /veiculos/9/orcamentos/15` (corrige o km e aprova):

```json
{"km": 31500, "status": "APROVADO"}
```

Exemplo de `PATCH /veiculos/9/orcamentos/15/itens/62`:

```json
{"quantidade": "1.00", "valor_unitario": "12.00"}
```

Resposta (200):

```json
{"id": 62, "id_categoria": 10, "descricao": "Pastilha de freio dianteira", "tipo": "PECA", "quantidade": "1.00", "valor_unitario": "12.00", "subtotal": "12.00"}
```

Respostas observadas:

| Requisição | Status | Resultado |
|---|---|---|
| Dono corrige oficina, data ou km de orçamento `PENDENTE` | 200 | só os campos enviados mudam; o status continua `PENDENTE` |
| Corrigir e aprovar (ou recusar) na mesma requisição | 200 | as duas mudanças gravadas juntas |
| Corrigir e aprovar orçamento sem itens | 409 | `Não é possível alterar este orçamento.`; **nada** é gravado, nem a correção |
| Qualquer mudança em orçamento `APROVADO` ou `RECUSADO` (corrigir, apagar, mexer em item) | 409 | `Não é possível alterar este orçamento.`; nada muda |
| Oficina de outro usuário, sem dono ou inexistente | 422 | `Oficina inválida.`, a mesma resposta nos três casos |
| Corpo vazio, `null` em qualquer campo, `status` `PENDENTE`, data futura, km fora do limite, campo extra (`id`, `id_veiculo`, `total`) | 422 | erro de validação; nada muda |
| Dono apaga orçamento `PENDENTE` | 204 | orçamento e itens apagados; os outros orçamentos do veículo ficam |
| Apagar o único orçamento de um veículo | 204 | depois disso, o `DELETE` do veículo deixa de dar 409 |
| Dono corrige item | 200 | subtotal e total recalculados; categoria inexistente dá 422 (`Categoria inválida.`) |
| Dono apaga item | 204 | os outros itens ficam; um orçamento que ficou sem itens não pode ser aprovado (409) |
| Item de outro orçamento (do mesmo dono ou de outro usuário) pela URL deste orçamento | 404 | `Item não encontrado.`, igual a um item inexistente; nada muda |
| Orçamento alheio, veículo alheio, ids que não combinam ou inexistentes | 404 | `Orçamento não encontrado.`, corpo idêntico; nada muda |
| Sem token ou com token forjado | 401 | — |

Decisões:

- **Ordem das respostas:** 404 do orçamento (posse) → 404 do item → 409 (estado) → 422 (oficina ou categoria). Com corpo válido, o intruso recebe sempre o 404 do orçamento, sem saber se o item existe ou se o orçamento já foi decidido; corpo inválido dá 422 antes de qualquer consulta, igual para todo alvo.
- **O item precisa ser daquele orçamento:** a consulta do item filtra pelo id do item **e** pelo orçamento já validado (`buscar_item_do_orcamento`). Passar o id de um item de outro orçamento, mesmo do próprio dono, dá 404.
- **Tudo ou nada:** a correção e a decisão são gravadas no mesmo `commit`; se a aprovação for recusada (sem itens), a correção também não fica.
- **Apagar o orçamento apaga os itens** na mesma transação, antes do orçamento. Um orçamento pendente não tem manutenção (só o aprovado tem), então nada mais aponta para ele.
- **Trava da linha do orçamento:** as quatro rotas buscam o orçamento com `with_for_update(of=Orcamento)`, como o `POST` de item e a aprovação. Uma mudança que chega no meio da aprovação espera e recebe 409; um item cadastrado no meio da exclusão do orçamento espera e recebe 404, sem deixar item solto. As rotas não travam o veículo, então a ordem das travas continua a da exclusão de conta (veículo → orçamento), sem risco de uma esperar a outra.
- **Recusa do banco não vira 500:** se o `commit` for recusado por uma restrição, a rota desfaz tudo, registra o erro no log (sem dados do usuário) e responde 409 ou 422.

**Para o app.** Mostre os botões de editar e apagar só em orçamento `PENDENTE`. Depois de apagar o último item, avise que o orçamento precisa de pelo menos um item para ser aprovado.

### Alertas do orçamento

Os alertas apontam o que merece atenção antes de aprovar. São **calculados a cada consulta**, a partir dos itens atuais do orçamento, e não ficam gravados: enquanto o orçamento está `PENDENTE` os itens mudam, e um alerta gravado ficaria velho. A tabela `alertas` do modelo original, que nunca foi usada, saiu na migração `b7e3c1d9a5f2`.

```
GET .../alertas → buscar_orcamento_do_usuario (dono no WHERE) → montar_itens
               → tetos (precos_referencia) + intervalos (categorias_item) + histórico (aprovados do mesmo veículo)
               → gerar_alertas → lista ordenada
```

A rota só busca os dados. Quem decide são funções puras em `api/alertas.py`, que recebem a lista de itens (a mesma que o `GET` do orçamento mostra, montada por `montar_itens`), os tetos, os intervalos, o histórico, o km e a data do orçamento, e não tocam no banco.

| Alerta | Regra | Severidade | Aponta para |
|---|---|---|---|
| `MAO_OBRA_ALTA` | soma dos itens `MAO_OBRA` (diagnóstico incluído) **maior que** 50% do total (`LIMITE_MAO_OBRA`) | `MEDIA` | o orçamento (`id_item` nulo) |
| `ITEM_DUPLICADO` | mesma descrição depois de `normalizar_descricao`: sem acentos, espaços, pontuação e maiúsculas (`Bomba d'água`, `BOMBA DAGUA` e `bomba-d agua` viram `bombadagua`) | `ALTA` | a **segunda** ocorrência em diante |
| `VALOR_ZERADO` | `valor_unitario` igual a zero | `ALTA` | o item |
| `PRECO_ACIMA_MEDIA` | item `PECA` com `valor_unitario` **maior que** o teto da categoria (maior `valor_max` da fonte `MANUAL`) | `ALTA` se passar de 20% (`LIMITE_PRECO_ALTA`), senão `MEDIA` | o item |
| `TROCA_RECENTE` | item `PECA` cuja categoria foi trocada num orçamento `APROVADO` anterior **do mesmo veículo** e **nenhum** intervalo da categoria (km ou meses completos) foi atingido; vale a troca mais recente (empate de data: a de maior km); categoria sem intervalo é ignorada | `ALTA` | o item |

A lista sai ordenada por severidade (`ALTA`, `MEDIA`, `BAIXA`) e, dentro dela, pelo `id_item`, com o alerta do orçamento inteiro por último.

Resposta de `GET /veiculos/2/orcamentos/5/alertas` (orçamento 5 do seed: óleo e filtro trocados de novo 2.200 km depois do orçamento 4, aprovado, e mão de obra de R$ 350):

```json
[
  {"tipo": "TROCA_RECENTE", "severidade": "ALTA", "id_item": 21, "mensagem": "O item 'Óleo 0W20 sintético (litro)' foi trocado há 2200 km e 1 meses."},
  {"tipo": "TROCA_RECENTE", "severidade": "ALTA", "id_item": 22, "mensagem": "O item 'Filtro de óleo' foi trocado há 2200 km e 1 meses."},
  {"tipo": "MAO_OBRA_ALTA", "severidade": "MEDIA", "id_item": null, "mensagem": "Mão de obra representa 51.09% do total (limite de 50%)."}
]
```

Respostas observadas:

| Requisição | Status | Resultado |
|---|---|---|
| Orçamento 3 do seed (kit correia caro, bomba d'água lançada duas vezes) | 200 | `PRECO_ACIMA_MEDIA` `ALTA` no item 10 (38%), `ITEM_DUPLICADO` no 12, `PRECO_ACIMA_MEDIA` `MEDIA` nos itens 11 e 12 (18,75%) |
| Orçamento 13 do seed (bico diesel a R$ 1.500, teto R$ 1.200) | 200 | `PRECO_ACIMA_MEDIA` `ALTA` (exatamente 25%) |
| Preço igual ao teto, ou categoria sem teto (mão de obra) | 200 | sem alerta de preço |
| Troca anterior `PENDENTE`/`RECUSADA`, com data posterior, de outro veículo do mesmo dono ou de outro usuário | 200 | sem `TROCA_RECENTE` |
| Orçamento sem itens, ou sem nada a apontar | 200 | `[]` |
| Todos os itens com valor zero | 200 | um `VALOR_ZERADO` por item, sem divisão por zero |
| Orçamento já `APROVADO` ou `RECUSADO` | 200 | os alertas continuam (servem de histórico) |
| Sem token ou com token forjado | 401 | — |
| Orçamento alheio, veículo alheio, ids que não combinam ou inexistentes | 404 | `Orçamento não encontrado.`, corpo idêntico |
| Id `0`, `abc`, `1 OR 1=1` ou acima de 2.147.483.647 | 422 | — |
| `POST`, `PUT`, `PATCH` ou `DELETE` na rota | 405 | — |

Decisões:

- **Duplicado pela descrição, não pela categoria:** pela categoria, amortecedor dianteiro e traseiro (trocar os dois é normal) virariam alerta. Preço diferente não esconde a repetição.
- **Limite estrito:** exatamente 50% não alerta.
- **Severidades** seguem o `seed.sql`: cobrança em dobro e item sem valor são `ALTA`; mão de obra alta pode ter explicação (serviço difícil com peça barata) e é `MEDIA`.
- **Teto por preço unitário:** a faixa é por unidade (litro, frasco, jogo); comparar o subtotal faria 4 litros de óleo baratos parecerem caros.
- **Só itens `PECA`** geram preço acima do teto e troca recente: o teto e o intervalo são de peça.
- **Faixas `MANUAL`:** as categorias de peça têm faixa no `seed.sql`, pesquisada no varejo online em 05/11/2026; o teto é o maior preço achado × 1,5 (revenda da oficina) e cada linha traz a fonte. Mão de obra, serviços e consumíveis não têm teto.
- **Sem trava:** a rota só lê. Travar a linha faria a aprovação e a inclusão de itens esperarem cada consulta, sem impedir nenhuma corrida.

Segurança:

- **O dono continua no `WHERE`** (`buscar_orcamento_do_usuario`): o intruso recebe o mesmo 404 de um orçamento inexistente, sem saber se há alertas.
- **Consultas internas também filtram:** o `TROCA_RECENTE` lê orçamentos anteriores, e a consulta filtra pelo veículo do orçamento já validado (`orcamento.id_veiculo`, nunca o id da URL). Sem esse filtro, a troca aprovada de outro usuário apareceria como "anterior" e a mensagem do alerta vazaria o km e a época da manutenção alheia (um IDOR por um caminho lateral). Um teste cria a troca no veículo do intruso e confere que o dono não recebe alerta; a mutação que compara com `Veiculo.id` (coluna com coluna, sem filtrar nada) derruba 21 testes.
- **Tetos não têm dono:** `precos_referencia` é catálogo compartilhado, como as categorias, e a consulta não filtra por usuário (não é IDOR). O risco futuro é outro: quando o teto vier dos preços lançados pelos usuários (fonte `HISTORICO`), alguém pode lançar preços falsos para mexer nele (envenenamento de dados). Por isso só a fonte `MANUAL` conta hoje.
- **XSS na mensagem:** a mensagem repete a descrição digitada, e na S3 a descrição virá do PDF da oficina. A API devolve JSON e guarda o texto original; quem mostrar a mensagem numa tela precisa escapar o texto na saída (o React faz isso por padrão; o risco é usar `innerHTML` ou `dangerouslySetInnerHTML`), para que um `<script>` gravado na descrição não rode no navegador de quem abre o orçamento (XSS armazenado).

### Histórico de manutenções

A manutenção é o serviço feito a partir de um orçamento **aprovado**. Aprovar não cria a manutenção sozinho: a data e o km do serviço só existem depois que o carro sai da oficina, então o dono registra a manutenção quando o serviço acontece.

```
orçamento PENDENTE ──→ APROVADO ──→ POST .../manutencao (data, km, tipo) ──→ histórico do veículo
```

Exemplo de `POST /veiculos/9/orcamentos/15/manutencao` (com o cabeçalho `Authorization`):

```json
{"data": "2026-10-22", "km": 31200, "tipo": "PREVENTIVA"}
```

Resposta (201):

```json
{"id": 8, "id_veiculo": 9, "id_orcamento": 15, "data": "2026-10-22", "km": 31200, "tipo": "PREVENTIVA", "status": "CONCLUIDA", "descricao": null, "categorias": []}
```

Na manutenção de orçamento, `descricao` vem `null` e `categorias` vem vazia: o que foi trocado está nos itens do orçamento.

`GET /veiculos/9/manutencoes` devolve a lista do veículo, da data mais recente para a mais antiga (empate de data: a registrada por último primeiro).

Respostas observadas:

| Requisição | Status | Resultado |
|---|---|---|
| Dono registra em orçamento `APROVADO` | 201 | manutenção gravada, `status` `CONCLUIDA` |
| Data igual à emissão do orçamento e km igual ao do orçamento | 201 | aceitos (o serviço pode ser feito no dia do orçamento) |
| Segunda manutenção no mesmo orçamento | 409 | `Este orçamento já tem manutenção registrada.`; a primeira não muda |
| Orçamento `PENDENTE` ou `RECUSADO` | 409 | `Só orçamento aprovado gera manutenção.`; nada é gravado |
| 5 pedidos simultâneos no mesmo orçamento | 201 + 4 × 409 | uma linha só no banco |
| Data futura, data inválida, km negativo, acima de 6.000.000, decimal ou `Infinity`, tipo fora da lista | 422 | erro de validação |
| Data anterior à emissão do orçamento | 422 | `loc` `["body", "data"]` |
| Km menor que o do orçamento | 422 | `loc` `["body", "km"]` |
| `status`, `id`, `id_orcamento` ou `km_atual` no corpo | 422 | `extra_forbidden` |
| Sem token ou com token forjado | 401 | — |
| Orçamento alheio, veículo alheio, ids que não combinam ou inexistentes (inclusive orçamento alheio ainda `PENDENTE`) | 404 | `Orçamento não encontrado.`, corpo idêntico; nada é gravado |
| Listar veículo alheio ou inexistente | 404 | `Veículo não encontrado.`, corpo idêntico |
| Listar veículo do dono sem manutenção | 200 | `[]` |

Decisões:

- **Rota própria, dentro do orçamento:** `POST .../orcamentos/{id}/manutencao` (no singular, porque é uma por orçamento). A chave `UNIQUE` em `manutencoes.id_orcamento`, que já existia no banco, é a regra.
- **O corpo traz só `data`, `km` e `tipo`.** O `status` nasce `CONCLUIDA` (padrão do banco) e o orçamento vem da URL já validada; qualquer outro campo dá 422 (`forbid`).
- **Regras puras:** `data_manutencao_valida` e `km_manutencao_valido` em `api/regras.py`. O serviço não pode ser anterior ao orçamento nem ter km menor que o anotado nele. A data futura é barrada no schema, como a emissão do orçamento.
- **Ordem das respostas:** 404 (posse) → 409 (estado) → 422 (coerência com o orçamento). O intruso recebe o mesmo 404 para orçamento pendente, aprovado ou inexistente, sem descobrir o estado do orçamento alheio.
- **`CHECK (km >= 0)` no banco** (migração `5e1c7a9d2b40`), como no orçamento e no veículo: o schema já barra o km negativo, e o banco barra quem gravar por outro caminho.
- **Listagem com 404 para veículo alheio**, não lista vazia: uma lista vazia diria ao intruso que o veículo existe.

Segurança:

- **O dono continua no `WHERE`:** o `POST` usa `buscar_orcamento_do_usuario` (orçamento, veículo e dono numa consulta só), e o `GET` busca o veículo com o dono e filtra as manutenções pelo **veículo já validado** (`veiculo.id`, nunca o id da URL).
- **Uma manutenção por orçamento, com duas camadas:** o `POST` trava a linha do orçamento (`with_for_update`) e confere se já há manutenção; se mesmo assim dois pedidos chegarem juntos, a chave `UNIQUE` barra o segundo, e o `IntegrityError` vira 409, nunca 500.

### Manutenção sem orçamento

Quem começa a usar o app não tem histórico, e sem histórico o alerta `TROCA_RECENTE` ("você trocou isso há pouco") só funcionaria meses depois. A manutenção sem orçamento registra um serviço feito antes, ou feito sem orçamento, com o que o alerta precisa: data, km e as categorias trocadas (decisões D4 e D5 da Fase 5).

Exemplo de `POST /veiculos/9/manutencoes`:

```json
{"data": "2026-01-10", "km": 30000, "tipo": "PREVENTIVA", "descricao": "Troca de óleo e filtro", "categorias": [2, 6]}
```

Resposta (201):

```json
{"id": 9, "id_veiculo": 9, "id_orcamento": null, "data": "2026-01-10", "km": 30000, "tipo": "PREVENTIVA", "status": "CONCLUIDA", "descricao": "Troca de óleo e filtro", "categorias": [2, 6]}
```

`DELETE /veiculos/9/manutencoes/9` apaga a manutenção, com ou sem orçamento (204). Não há `PATCH`: um lançamento errado se corrige apagando e lançando de novo. Apagar a manutenção de um orçamento aprovado libera o orçamento para registrar outra.

Respostas observadas:

| Requisição | Status | Resultado |
|---|---|---|
| Dono lança no próprio veículo | 201 | manutenção gravada com o veículo, sem orçamento, e uma linha por categoria; as categorias voltam em ordem crescente |
| Limites: data de hoje, km 6.000.000, descrição de 255 caracteres, 20 categorias | 201 | aceitos |
| Corpo sem algum campo, `null`, lista vazia, mais de 20 categorias, categoria repetida, id 0, negativo ou acima do `INTEGER`, descrição vazia, só espaços, com mais de 255 caracteres ou com byte nulo, data futura, km fora do limite, `Infinity`, tipo fora da lista | 422 | nada gravado |
| `id_orcamento`, `id_veiculo`, `id_oficina`, `valor` ou `status` no corpo | 422 | `extra_forbidden` (sem valor nem oficina, decisão D4) |
| Categoria que não existe (sozinha ou junto com uma válida) | 422 | `Categoria inválida.`, `loc` `["body", "categorias"]`; nada gravado |
| Intruso lança no veículo alheio, ou em veículo inexistente | 404 | `Veículo não encontrado.`, corpo idêntico; nada gravado |
| Dono apaga manutenção sem orçamento | 204 | manutenção e categorias apagadas |
| Dono apaga manutenção de orçamento | 204 | apagada; o orçamento aceita uma manutenção nova |
| Manutenção alheia, de outro veículo do dono pela URL deste, inexistente, ou já apagada | 404 | `Manutenção não encontrada.`, corpo idêntico; nada muda |
| Sem token ou com token forjado | 401 | — |
| `DELETE /veiculos/{id}` com manutenção | 409 | `Veículo possui orçamentos ou manutenções vinculados.`; depois de apagar a manutenção, 204 |
| Troca recente: lançada antes do orçamento, na mesma categoria de uma peça, dentro do intervalo | 200 | alerta `TROCA_RECENTE` com o km e os meses desde a lançada |
| Lançada e orçamento aprovado anteriores na mesma categoria | 200 | vale a troca mais recente das duas |
| Lançada em outra categoria, com data posterior ao orçamento, em outro veículo do dono ou por outro usuário; ou já apagada | 200 | não conta |

Decisões:

- **Sem valor e sem oficina** (D4): um valor informado sem orçamento não entra na comparação com a comunidade, que só usa itens de orçamentos aprovados.
- **Categorias numa tabela própria** (`manutencoes_categorias`), com chave primária (manutenção, categoria): a mesma categoria não entra duas vezes. A rota confere as categorias antes de gravar (422 sem tocar no banco); a chave estrangeira é a segunda camada.
- **`DELETE` sem `PATCH`** (D5). As categorias saem junto pela cascata (`ON DELETE CASCADE`), a única cascata além das sessões.
- **A lista passa a filtrar pelo veículo da manutenção** (`manutencoes.id_veiculo`), não mais pelo veículo do orçamento, para trazer os dois tipos; a ordem e a paginação são as mesmas. As categorias da página vêm numa consulta só (sem N+1).

Segurança:

- **Dono no `WHERE`:** o `POST` busca o veículo com o dono; o `DELETE` busca a manutenção pelo id, pelo veículo da URL e pelo dono do veículo numa consulta só, e apaga pelo id já validado.
- **A troca recente filtra pelo veículo do orçamento já validado** (`orcamento.id_veiculo`) também na consulta nova; sem esse filtro, a manutenção de outra pessoa vazaria pelo alerta.
- **Orçamento de outro veículo barrado no banco:** a chave estrangeira composta impede gravar uma manutenção com o orçamento de um veículo e o `id_veiculo` de outro, mesmo por fora da API.
- **Trava do veículo ao lançar e ao registrar a manutenção de orçamento** (`FOR KEY SHARE`, antes do orçamento), como na criação de orçamento: um lançamento que chega no meio da exclusão do veículo ou da conta espera e recebe 404, em vez de virar erro de chave estrangeira; a exclusão de conta apaga as manutenções pelo veículo (as duas espécies).

**Para o app.** No primeiro uso, ofereça "registrar serviços anteriores" com as categorias mais comuns (óleo, filtros, pastilhas, correia). Mostre `descricao` e `categorias` só quando `id_orcamento` for `null`; na manutenção de orçamento, mostre os itens do orçamento.

### Comparação com a comunidade

Responde à pergunta "esse preço está caro para o meu carro?". Para cada item do orçamento, mostra quanto **outros usuários** pagaram pelo mesmo tipo de item no mesmo carro (a mediana) e a faixa de preço pesquisada no mercado.

```
GET .../comparacao → buscar_orcamento_do_usuario (dono no WHERE) → montar_itens
                  → valores dos outros usuários (mesmo carro, mesma categoria, aprovados, 24 meses)
                  → faixas MANUAL (precos_referencia)
                  → referencia_comunidade + gerar_comparacao → um registro por item
```

Exemplo de `GET /veiculos/9/orcamentos/15/comparacao` (com o cabeçalho `Authorization`): o dono recebeu R$ 690 por um kit correia, e 5 outros usuários com o mesmo carro pagaram R$ 400, 420, 430, 450 e 500.

```json
[{"id": 41, "id_categoria": 13, "descricao": "Kit correia dentada", "tipo": "PECA",
  "quantidade": "1.00", "valor_unitario": "690.00", "subtotal": "690.00",
  "comunidade": {"mediana": "430.00", "usuarios": 5, "diferenca_percentual": "60.5"},
  "mercado": {"valor_min": "350.00", "valor_max": "500.00"}}]
```

Regras:

| Regra | Como funciona |
|---|---|
| Mesmo carro | marca e modelo iguais depois de minúsculas, sem acento e sem espaços repetidos (`FIAT`, `fiat ` e `Fíat` são o mesmo), e o mesmo combustível. O ano não entra |
| Mesmo tipo de item | a mesma categoria; a comparação é pelo **valor unitário** (o preço do litro, da peça, do serviço) |
| O que entra | só itens de orçamentos **aprovados** de **outros** usuários, emitidos nos últimos **24 meses**, com valor maior que zero |
| Conta com mais de 30 dias | só entram usuários cadastrados há **mais de 30 dias**, contados na hora da consulta: quem cria contas para mexer na referência precisa esperar. O histórico que um usuário novo lança no primeiro dia passa a contar quando a conta completa 30 dias |
| Um valor por usuário | cada usuário entra com a mediana dos próprios valores; quem lançou 10 orçamentos conta uma vez |
| Mediana, não média | um valor absurdo não puxa a referência: com 4 × R$ 420 e 1 × R$ 5.000, a média seria R$ 1.336 e a mediana fica em R$ 420 |
| Mínimo de 5 usuários | abaixo disso, `comunidade` é `null`: com 1 usuário, a "média" seria o preço exato que aquela pessoa pagou |
| Faixa de mercado | a faixa `MANUAL` da categoria (menor mínimo e maior máximo), mostrada sempre que existe, com ou sem comunidade |
| Categorias genéricas | "Mão de obra" e "Material de consumo/diversos" ficam sem referência: misturam serviços diferentes (a mão de obra de uma troca de óleo e a de uma embreagem) |
| Categorias de serviço | a mão de obra lançada numa categoria "Serviço: ..." (troca de óleo e filtros, revisão periódica, freios, correia dentada e bomba d'água, embreagem, suspensão, injeção eletrônica, ignição, arrefecimento, elétrica) tem referência da comunidade como qualquer categoria; não tem faixa de mercado |

Respostas observadas:

| Requisição | Status | Resultado |
|---|---|---|
| 5 outros usuários com o mesmo carro e a mesma categoria | 200 | `comunidade` com mediana, usuários e diferença |
| 4 outros usuários, ou o 5º com orçamento pendente, recusado, de 1 dia antes da janela, de outro modelo, marca ou combustível, com valor zero ou com conta de menos de 30 dias | 200 | `comunidade` `null`; `mercado` continua |
| Os 4 outros + o próprio dono em outro veículo do mesmo modelo | 200 | `comunidade` `null` (o dono não conta como comunidade) |
| Item de "Mão de obra" com 5 usuários | 200 | `comunidade` e `mercado` `null` |
| Item de "Serviço: freios" com 5 usuários | 200 | `comunidade` com mediana, usuários e diferença; `mercado` `null` |
| Orçamento sem itens | 200 | `[]` |
| Sem token ou com token forjado | 401 | — |
| Orçamento alheio, veículo alheio, ids que não combinam ou inexistentes | 404 | `Orçamento não encontrado.`, corpo idêntico |
| Id `0`, negativo, texto ou acima do limite do `INTEGER` | 422 | erro de validação |
| `POST`, `PUT`, `PATCH`, `DELETE` | 405 | nada muda |

Decisões:

- **Calculado a cada consulta**, sem tabela nova nem migração: o volume ainda é pequeno, e uma referência gravada ficaria velha a cada aprovação.
- **Enquanto não há 5 usuários**, a faixa de mercado é a base. Não se criam orçamentos fictícios para encher a referência: eles entrariam na mediana como se fossem preços reais.
- **A resposta reaproveita os itens do `GET` do orçamento** (`montar_itens`), na mesma ordem e com o mesmo subtotal.

Segurança:

- **Dono no `WHERE`:** a rota usa `buscar_orcamento_do_usuario`, como as outras rotas de orçamento.
- **Dados de outros usuários de propósito, só agregados:** a resposta traz a mediana e a quantidade de usuários, e nunca o valor de alguém, o mínimo, o máximo, a oficina ou a descrição. O `response_model` é a lista branca.
- **A consulta interna parte do veículo já validado** (`orcamento.id_veiculo`): o dono que fica de fora e a marca, o modelo e o combustível comparados são os do objeto validado, nunca os ids da URL.
- **Limites aceitos** (contas falsas, inferência, consulta sem índice): ver [Limitações conhecidas](#limitações-conhecidas) e `docs/seguranca.md`.

### Testes automatizados

Os testes ficam em `tests/` e usam pytest com o `TestClient` do FastAPI: a API roda dentro do processo do teste e conversa com um PostgreSQL de verdade (nada de banco falso, porque parte do que se testa são regras do próprio banco, como a trava de linha e as chaves estrangeiras).

```bash
pytest                       # tudo (cerca de 3min20)
pytest -m "not lento"        # pula a corrida com threads e a medição de tempo do login
pytest -m "not fuzz"         # pula o fuzzing (Schemathesis e byte nulo)
pytest tests/test_aprovacao.py -v
pytest --cov --cov-report=term-missing   # mostra as linhas da api/ sem teste
```

| Arquivo | O que cobre |
|---|---|
| `test_regras.py`, `test_schemas.py` | funções puras e schemas, sem banco |
| `test_auth.py` | token, login (mensagem e tempo iguais nos dois erros), 16 formas de token forjado e `GET /usuarios/me` |
| `test_exclusao_conta.py` | exclusão da conta: todos os dados apagados (conferidos tabela por tabela), conta vizinha intacta, senha errada, limite por conta (429 sem conferir a senha), corpo inválido, tokens forjados, sessão fechada, e as corridas com cadastro de veículo, orçamento, item e login no meio da exclusão |
| `test_sessoes.py` | sessão: login guarda só o hash, rotação, reuso que fecha a sessão, logout imediato sem derrubar outras sessões, sessão de outro usuário no token, prazos (sem uso e teto), usuário apagado, limite de 10 sessões, rajada de renovação, corpo inválido e limite por IP |
| `test_veiculos.py` | CRUD e listagem, dono dos dados (IDOR), injeção, campos gigantes, valores quebrados, 409 ao apagar veículo com orçamento |
| `test_orcamentos.py` | criar, listar e consultar orçamento, adicionar item, IDOR aninhado, oficina de outro usuário ou sem dono, total da lista igual ao do detalhe, consultas que não crescem com o número de orçamentos |
| `test_paginacao.py` | as quatro listas paginadas: páginas juntas iguais à lista completa, fim da lista, padrão de 50, extremos aceitos, dados de outro usuário fora de toda página, total do orçamento igual ao do detalhe e parâmetros inválidos (zero, negativo, acima do teto, gigante, texto, `Infinity`, byte nulo) |
| `test_oficinas.py` | cadastrar e listar oficinas: dono vindo do token, campos proibidos, nome, cidade e telefone inválidos, ordem alfabética com acento, oficina sem dono fora da lista, tokens forjados |
| `test_aprovacao.py` | aprovação e o red team (R1 a R8), inclusive a corrida |
| `test_orcamento_edicao.py` | corrigir e apagar orçamento e item pendentes: só os campos enviados, corrigir e decidir juntos (tudo ou nada), 409 depois da decisão, oficina e categoria inválidas, corpo inválido, item de outro orçamento, IDOR, tokens forjados, erro do banco sem 500 e as corridas com aprovação, cadastro de item e exclusão |
| `test_alertas.py` | regras puras dos alertas: normalização da descrição, limite da mão de obra, duplicados, ordem e os orçamentos 3, 5 e 11 do seed |
| `test_alertas_historico.py` | regras puras do preço acima do teto e da troca recente: limites, unitário × subtotal, troca mais recente, empate, intervalos só de meses e ordem final |
| `test_manutencao_avulsa.py` | manutenção sem orçamento: lançar (limites, categorias em ordem), corpo inválido, categoria inexistente ou repetida, IDOR, tokens forjados, apagar os dois tipos, 404 idênticos, 409 ao apagar o veículo, troca recente (mesmo veículo, a mais recente, outra categoria, data posterior, outro veículo, outro usuário, apagada), as restrições do banco, erro do banco sem 500 e a trava do veículo |
| `test_manutencoes.py` | registrar e listar manutenções (inclusive a ordem das travas, veículo antes do orçamento, contra o deadlock com a exclusão): regras de data e km, uma por orçamento, rajada simultânea, corpo adulterado, ids adulterados, tokens forjados, IDOR aninhado e lateral, ordem da lista e o `CHECK` do km no banco |
| `test_alertas_api.py` | a rota de alertas: resposta, os 14 orçamentos do seed, teto só da fonte `MANUAL`, troca recente (status, data, outro veículo, outro usuário), ids adulterados, tokens forjados e IDOR |
| `test_comparacao.py` | regras puras da comparação: janela de meses (fim de mês e 29/02), mínimo de usuários, mediana par e ímpar, um valor por usuário, valor falso que não puxa a mediana, diferença percentual e categorias genéricas |
| `test_comparacao_api.py` | a rota de comparação: mediana com 5 usuários, mínimo, dono fora da comunidade, só aprovados, janela de 24 meses no limite, outro modelo, marca e combustível, normalização de marca e modelo, valor zero, um valor por usuário, as duas categorias genéricas, faixa só da fonte `MANUAL`, resposta sem dado dos outros, faixa do seed, ids adulterados, tokens forjados e IDOR |
| `test_formatos.py`, `test_enums.py` | formatação de valores e meses; enums do Python iguais aos do banco |
| `test_limite.py` | limite de tentativas: regra pura, 429 no login e no cadastro, e-mail inexistente, *password spraying*, cabeçalho de IP forjado, rajada simultânea, o semáforo do argon2 e o IP atrás de proxy |
| `test_catalogo.py` | o `catalogo.sql` é igual às linhas do seed, sem dados de teste (nem oficinas) e sem comandos que apagam |
| `test_registros.py` | o log dos erros do banco e do 429 não traz e-mail, senha nem a consulta |
| `test_seed.py` | dados do `seed.sql`: dono do veículo 1, orçamento 3 = `2146.00`, a manutenção do veículo 1, as oficinas próprias de cada usuário e orçamentos só com oficina do dono do veículo |
| `test_fuzz.py` | fuzzing gerado pelo Schemathesis a partir do `/openapi.json` (nenhum 500, resposta dentro do schema) e o byte nulo em todo campo de texto |
| `test_cabecalhos.py` | os cabeçalhos de segurança na resposta, em rota normal e em erro |
| `test_status.py` | a rota `/` devolve só o nome e a versão, sem token, iguais aos do `/openapi.json`; toda rota documenta os seus 401, 404 e 409 |
| `test_migracoes.py` | o `schema.sql` registra a última migração, e o banco tem as chaves, restrições e índices com os nomes que o `downgrade` apaga (inclusive o `ON DELETE CASCADE` das sessões e a chave composta da manutenção) |
| `test_cors_aplicativo.py` | o CORS por origem: a origem da lista manda `Authorization`, `PATCH` e `DELETE`, sem credenciais e com `Vary: Origin`; a origem da lista também lê as respostas de erro (401, 404); origens fora da lista (outra porta, `https`, `127.0.0.1`, subdomínio com o mesmo começo, `null`) recebem 400 no pedido de verificação e continuam no CORS público; lista vazia bloqueia todos; a variável recusa `*`, barra no fim, caminho, maiúsculas e outros esquemas; sem a variável, a lista fica vazia |
| `test_tipos_do_app.py` | os tipos escritos à mão no app (`app/src/api/tipos.ts`: sessão, veículo, oficina, orçamento, item, alerta, comparação, categoria e os enums) têm os mesmos campos, opcionais e tipos do `/openapi.json`; os limites do formulário (`app/src/dados/limites.ts`) são os mesmos da API |
| `app/testes/*.test.ts?(x)` (jest) | as telas, renderizadas com as rotas de verdade (`renderRouter`) e uma API falsa em memória: lista de veículos depois do login, paginação, cadastrar, editar (sem placa em branco), apagar com confirmação e o 409, id inválido na URL sem chamar a API, oficinas, orçamentos (criar com item, alertas, decidir, editar, apagar, 409), leitura de valores e datas, todas as telas com dados levam ao login sem sessão; login e cadastro levam à tela inicial, sair volta ao login, "Carregando..." enquanto restaura, erro ao abrir com "Tentar de novo"; e a sessão do app: fila única (inclusive 401 tardio e pedido que começa durante a renovação), token novo guardado antes de repetir, vencimento do token de acesso, renovação sem resposta, 429 com `Retry-After` respeitado, 401/422/500 na renovação, logout (com 401, 429, erro do servidor, sem rede e com renovação em andamento), restauração ao abrir o app, cofre do celular e da web, mensagens de erro |
| `test_categorias.py` | a rota pública `/categorias` (lista branca, ordem, só `GET`) e o CORS (`GET` e `POST` com JSON, sem credenciais, sem o cabeçalho `Authorization`, `Retry-After` exposto, CORS também nas respostas de erro) |

Como os testes foram montados:

- **Trava do banco.** O `tests/conftest.py` aborta antes do primeiro teste se o `DATABASE_URL` não apontar para `bdrevisa_teste`. Um `.env` esquecido apontando para o banco de desenvolvimento não é apagado por engano.
- **Cada teste cria e apaga os próprios dados.** A fixture `fabrica` cadastra usuários (e-mail aleatório), oficinas, veículos, orçamentos e itens **pela API** e apaga tudo no fim, mesmo quando o teste falha. Não se usa rollback por transação porque as rotas abrem a própria `Session`, e o teste de corrida precisa de `commit` de verdade para a trava funcionar.
- **Lixo é falha.** Uma fixture da sessão conta usuários, veículos, oficinas, orçamentos, itens, manutenções e as categorias delas antes e depois de tudo; se sobrar uma linha, o pytest acusa.
- **Sem credencial no código.** Os usuários do seed não têm senha (hash inválido de propósito). A fixture `login_seed` grava uma senha aleatória (`secrets.token_urlsafe`) só durante o teste e devolve o hash original no fim.
- **O teste confere o efeito, não só o status.** Depois de um 404 ou 422, o teste confirma no banco que nada mudou (status do orçamento, contagem de itens, dono do veículo). Os 404 de "é de outro" e "não existe" são comparados pelo texto da resposta.
- **Testes com a marca `lento`:** a corrida aprovar × recusar (15 rodadas com `threading.Barrier`) e a medição de tempo do login. Rodam no CI; localmente dá para pular.

Para conferir que os testes pegam o defeito, duas mutações foram feitas na `api/` e desfeitas: tirar o `travar=True` do `PATCH` derruba o teste de corrida (`[200, 200]`), e tirar o filtro do dono da `buscar_orcamento_do_usuario` derruba os três testes de 404 idênticos. Nos alertas, sete mutações foram pegas, entre elas: ordenar a severidade como texto (`BAIXA` antes de `MEDIA`), trocar `>` por `>=` no limite, tirar a proteção da divisão por zero, tirar o `lower()` da normalização e trocar a busca do dono por `session.get` (IDOR), que derruba três testes de posse. Na parte B, mais onze, todas pegas: histórico sem o filtro do veículo (21 testes), sem o filtro `APROVADO`, sem o filtro de data, `Orcamento.id != Orcamento.id` (histórico sempre vazio), `min` no lugar de `max` e teto sem o filtro `MANUAL` (os dois últimos só caíram depois de um teste com faixas extras, porque o seed tem uma faixa por categoria), preço igual ao teto alertando, `>=` no limite de 20% e ignorar os meses.

**Banco de testes local.** Para ficar igual ao do CI, recrie o `bdrevisa_teste` a partir dos arquivos do repositório:

```bash
dropdb bdrevisa_teste
createdb bdrevisa_teste
psql -d bdrevisa_teste -f database/schema.sql
psql -d bdrevisa_teste -f database/seed.sql
```

**CI (`.github/workflows/ci.yml`).** A cada push e pull request, o GitHub Actions roda cinco jobs:

| Job | O que faz |
|---|---|
| `lint` | `ruff check` e `ruff format --check` |
| `test` | sobe um PostgreSQL 16 limpo como serviço, carrega `schema.sql` + `seed.sql`, gera um `JWT_SECRET` descartável (`openssl rand -hex 32`) e roda `pytest` (fuzzing incluído) com relatório de cobertura; falha se a cobertura da `api/` ficar abaixo de 95% (`--cov-fail-under=95` no `ci.yml`) |
| `seguranca` | `pip-audit` nas dependências fixadas e gitleaks em **todo o histórico** do Git (`fetch-depth: 0`) |
| `imagem` | monta a imagem Docker, confere que ela não roda como root e varre com o trivy (falha em vulnerabilidade `CRITICAL` ou `HIGH` que já tem correção) |
| `app` | instala o app pelo `package-lock.json` com `npm ci --ignore-scripts` (nenhum pacote roda script na instalação), roda ESLint, checagem de tipos, os testes do jest e o `npm audit`, que falha com qualquer vulnerabilidade fora da lista aceita |

Cuidados de segurança do workflow: `permissions: contents: read` (o token do job só lê o repositório); gatilho `pull_request`, nunca `pull_request_target` (este roda código de fork com acesso aos segredos do repositório); nenhum segredo real cadastrado no GitHub (a senha do banco do CI só existe dentro do contêiner descartável); dependências com versão fixada no `requirements_dev.txt`, então o CI instala exatamente o que foi testado; actions fixadas por **SHA do commit** (com a versão em comentário), porque uma tag como `@v5` pode ser movida para outro código; `persist-credentials: false` no checkout, para o token não ficar gravado no disco do job.

### Segurança do pipeline

O repositório é público, então o pipeline tenta impedir que um erro chegue a ele: segredo commitado, dependência com falha conhecida, código perigoso e entrada que derruba a API.

| Camada | Ferramenta | Onde roda | O que barra |
|---|---|---|---|
| Segredos | gitleaks + regra própria `url-com-senha` (`.gitleaks.toml`) | pre-commit (só o que vai ser commitado) e CI (histórico inteiro) | token, chave e URL de banco com senha |
| Código | ruff com as regras `S` (as do Bandit) | pre-commit e CI | `subprocess` com `shell=True`, `eval`, `assert` no código da `api/`, senha escrita no código |
| Dependências | pip-audit | CI | biblioteca fixada no `requirements_dev.txt` com vulnerabilidade publicada |
| Imagem | trivy | CI | pacote do sistema ou biblioteca dentro da imagem Docker com vulnerabilidade `CRITICAL` ou `HIGH` que já tem correção; imagem rodando como root |
| Atualizações | Dependabot (`.github/dependabot.yml`) | GitHub, toda semana | dependência e action desatualizadas (abre PR, o CI testa) |
| Entrada | Schemathesis (`tests/test_fuzz.py`) | CI e local | resposta 500 e resposta fora do contrato do `/openapi.json` |

Decisões:

- **gitleaks com regra própria:** as regras padrão pegam token do GitHub e chaves genéricas, mas **não pegaram** uma `DATABASE_URL` com senha (testado com um commit falso). A regra `url-com-senha` pega qualquer URL com usuário e senha antes do `@` (o formato da `DATABASE_URL`), exceto as senhas de exemplo (`postgres` do CI descartável, `SUA_SENHA` do `.env.example`, `pass` do `alembic.ini`).
- **gitleaks no CI pelo binário,** com versão fixa e checksum SHA-256 conferido antes de rodar, em vez de uma action de terceiro (que pediria o `GITHUB_TOKEN`).
- **trivy também pelo binário:** em março de 2026 as tags da action oficial do trivy foram reescritas para um código malicioso, e quem usava a action por tag executou esse código no próprio pipeline. Aqui o binário tem versão fixa e checksum conferido, e a versão escolhida já tinha semanas de uso.
- **`assert` liberado só em `tests/`:** com `python -O` todo `assert` some; uma checagem de segurança feita com `assert` na `api/` desapareceria em produção.
- **O ruff `S` não entende português:** ele procura nomes como `password` e `secret`, então `senha = "..."` passa. Quem cobre esse caso é o gitleaks.
- **Fuzzing com o token de um usuário do teste,** em duas rodadas por rota: ids sorteados (quase sempre 404, testa o caminho do intruso) e ids do próprio usuário (testa os corpos de verdade). Tudo o que o fuzzing cria é apagado no fim, e o contador de lixo continua valendo.

Achados do fuzzing (08/11/2026), corrigidos neste PR:

| Achado | Antes | Depois |
|---|---|---|
| Byte nulo (`\x00`) em `nome`, `marca`, `modelo`, `motor`, `placa`, `descricao` e na busca por placa: o PostgreSQL não aceita esse caractere em texto | **500** | 422 |
| 422 das regras checadas na rota (anos, elétrico, oficina e categoria inválidas, dados recusados) com `detail` em texto, enquanto o `/openapi.json` promete uma lista | resposta fora do contrato | `detail` em lista, no mesmo formato da validação do Pydantic (`api/erros.py`, `erro_422`) |

Para conferir que as verificações pegam o defeito, cada uma foi quebrada de propósito e desfeita: um commit com `DATABASE_URL` com senha (gitleaks barra no pre-commit e no histórico), uma dependência antiga com CVE (pip-audit falha), `shell=True` na `api/` (ruff `S602`) e o limite `le=2147483647` retirado do `IdCaminho` (o fuzzing derruba 7 rotas com 500, o mesmo achado R4 do red team, agora encontrado sozinho).

**O que essas ferramentas não garantem:** pip-audit verde só quer dizer que nenhuma biblioteca tem falha **publicada**; o gitleaks só acha segredo com formato conhecido; o fuzzing não entende regra de negócio (IDOR, por exemplo, continua coberto pelos testes de posse). São prevenção, não prova de segurança.

### Bateria de segurança

Todos os casos abaixo nasceram como scripts manuais e hoje são testes do pytest em `tests/`, rodados no CI a cada push.

**CRUD de veículos** (`test_veiculos.py` e `test_schemas.py`):

| Ataque | Resultado |
|---|---|
| S1: `POST` com `id`, `id_usuario` ou `criado_em` | 422 `extra_forbidden` |
| S2: `POST` com `marca = '; DROP TABLE veiculos;--` | 201, texto gravado igual ao enviado; a tabela segue intacta |
| S3: `PATCH` com placa `' OR '1'='1` (11 caracteres) | 422 `string_too_long` |
| S3: `PATCH` com placa `'OR 1=1--` (9 caracteres) e busca por ela | 200; a busca devolve só o veículo alterado |
| S4: `marca` e `modelo` com 10.000 caracteres | 422 `string_too_long` |
| S5: cilindrada `"inf"` e `"NaN"` | 422 `finite_number` |
| S5: `turbo = "talvez"` | 422 `bool_parsing` |
| S5: cilindrada `100` | 422 `decimal_whole_digits` |
| S5: `km_atual = 99999999999` | 422 `less_than_equal` |
| S6: respostas de `POST` e `PATCH` | sem `placa`, `id_usuario` e `criado_em` |

**Login e token** (`test_auth.py`):

| Ataque | Resultado |
|---|---|
| Senha errada × e-mail inexistente | 401 com a mesma mensagem; tempo parecido (medido em 19/10: 0,063 s × 0,060 s; o teste exige diferença menor que 0,08 s na mediana) |
| Usuário com hash inválido no banco (como os do seed) | 401, nunca 500 |
| Cadastro com e-mail repetido (em maiúsculas) | 409 |
| Senha de 129 caracteres, campo extra | 422 |
| Sem token, texto qualquer no lugar do token | 401 |
| Token com um caractere trocado (adulterado) | 401 |
| Token expirado | 401 |
| Token assinado com outro segredo | 401 |
| Token `alg: none` (sem assinatura) | 401 |
| Token sem `exp` | 401 |
| Token com `sub` que não é número | 401 (não 500) |
| Token válido de usuário apagado | 401 |

**Posse dos dados, com dois usuários** (`test_veiculos.py`):

| Ataque | Resultado |
|---|---|
| Criar veículo sem token ou com token falso | 401 |
| Dono gravado | é o do token (e muda de um usuário para outro) |
| Outro usuário lê por id ou por placa | 404, idêntico ao de veículo inexistente |
| Outro usuário altera | 404, e o veículo não muda |
| `PATCH` com `id_usuario` de outro | 422; o dono não muda |
| Outro usuário apaga | 404, e o veículo continua existindo |
| `PATCH` e `DELETE` sem token | 401 |

**Com os dados do seed** (`test_seed.py`, senha aleatória só durante o teste): só o dono vê o veículo 1; o dono recebe 409 ao apagar (tem orçamentos); os outros dois recebem 404. O 409 também é testado com um veículo e um orçamento criados pelo próprio teste.

**Orçamentos e itens, com dois usuários** (`test_orcamentos.py`):

| Ataque | Resultado |
|---|---|
| Criar orçamento no veículo de outro usuário | 404, e a contagem de orçamentos do veículo não muda |
| Veículo inexistente × veículo alheio | 404 com o mesmo corpo |
| `id`, `id_veiculo`, `status` ou `criado_em` no corpo do orçamento | 422 `extra_forbidden`, um campo por vez |
| `id_oficina` inexistente | 422, nunca 500 |
| `km` negativo, `km` com 11 dígitos, data futura, data `abc` | 422 |
| Ler o orçamento de outro usuário com o veículo do dono | 404 |
| **Ler o orçamento do dono com o próprio veículo** (IDOR aninhado) | 404 |
| Ler o orçamento de um veículo com o `veiculo_id` de outro veículo do mesmo dono | 404 |
| Os quatro 404 da leitura | corpos idênticos |
| Resposta da leitura | sem `criado_em`, `arquivo_url` e `texto_extraido`; `total` como texto |
| Orçamento 3 do seed pelo dono | 200, 6 itens, total `"2146.00"` |
| Criar item em orçamento alheio, com veículo alheio ou que não combina | 404, e a contagem de itens não muda |
| `id`, `id_orcamento` ou `subtotal` no corpo do item | 422 `extra_forbidden`, um campo por vez |
| `id_categoria` inexistente | 422, nunca 500 |
| `descricao` vazia, só com espaços ou com 256 caracteres | 422 |
| `quantidade` 0, negativa, `inf` ou `NaN` | 422 |
| `valor_unitario` negativo ou com 11 dígitos | 422 |
| Item em orçamento `RECUSADO` | 409, e nada é gravado |
| Item novo e `GET` seguinte | o total é recalculado pelo servidor |

**Aprovação de orçamento, com dois usuários** (`test_aprovacao.py`):

| Ataque | Resultado |
|---|---|
| Aprovar o orçamento de outro usuário com o veículo do dono | 404, e o status não muda |
| **Aprovar o orçamento do dono com o próprio veículo** (IDOR aninhado) | 404, e o status não muda |
| Veículo do mesmo dono que não é o do orçamento, ids inexistentes | 404, corpos idênticos aos anteriores |
| `status` `PENDENTE` (reabrir), `PAGO`, minúsculo, corpo vazio | 422, e o status não muda |
| `id`, `total` ou `id_veiculo` no corpo | 422 `extra_forbidden` |
| Aprovar duas vezes, aprovado → recusado, recusado → aprovado | 409, e o status não muda |
| Aprovar orçamento sem itens | 409, continua `PENDENTE` |
| Item novo em orçamento aprovado | 409 |

**Red team da aprovação** (1/11/2026, hoje em `test_aprovacao.py`). Depois que a rota passou nos testes de comportamento, a pergunta foi "como alguém quebraria isso?". Oito ataques; três acharam defeitos reais, corrigidos e testados de novo:

| # | Ataque | Antes | Depois |
|---|---|---|---|
| R1 | Oráculo de estado: o intruso tenta aprovar orçamento alheio já aprovado, já recusado ou sem itens (com o veículo do dono e com o próprio) | 404 idêntico ao inexistente | — |
| R2 | `status` com `null`, número, lista, objeto, espaços, `Aprovado`, A cirílico, byte nulo, nome do membro do enum, 100 mil caracteres; corpo como texto, lista, formulário ou na query | 422 | — |
| R3 | `{"status": Infinity}` (e `NaN`, `-Infinity`) cru no JSON | **500** | 422 |
| R4 | Ids adulterados: `0`, `-1`, `1e3`, `0x1`, `1 OR 1=1`, `2**31`, `2**63`, 30 dígitos, no caminho e no corpo (`id_oficina`, `id_categoria`) | **500** acima de 2.147.483.647 | 422 |
| R5 | `PUT`, `POST` e `DELETE` na URL do `PATCH` | 405 | — |
| R6 | Token forjado com o id do dono: sem `Bearer`, chave errada, `alg: none`, sem `exp`, expirado, assinatura cortada, usuário apagado | 401 | — |
| R7 | Corrida: aprovar e recusar o mesmo orçamento ao mesmo tempo (15 rodadas, as duas requisições largam juntas com `threading.Barrier`) | **duas decisões aceitas em 9 a 13 das 15 rodadas** | 0 de 15 |
| R8 | Colunas internas na resposta do `PATCH` | só os 6 campos do schema | — |

Os achados e as correções:

- **R3, o 500 do `Infinity`:** o Python aceita `Infinity` ao ler o JSON (vira `float('inf')`), o schema recusa, e o erro estourava ao montar a resposta 422, que devolvia o valor recebido (`inf` não existe em JSON). Correção: `api/erros.py` registra um handler de `RequestValidationError` que monta o 422 sem o campo `input`. De quebra, a API deixou de devolver ao cliente o que ele mandou (os 100 mil caracteres do R2, por exemplo). Vale para todas as rotas.
- **R4, o 500 dos ids gigantes:** o SQLAlchemy envia o id como `%(id_1)s::INTEGER` e o PostgreSQL recusa com `integer out of range` (todas as colunas `id` são `INTEGER`). O cliente só via um 500 genérico, mas qualquer um podia gerar erro à vontade e encher o log com a consulta. Correção: `IdCaminho = Annotated[int, Path(gt=0, le=2147483647)]` em todas as rotas e `le=2147483647` em `id_oficina` e `id_categoria`. A validação acontece antes do banco. O id `1.0` continua dando 404: o Pydantic converte `"1.0"` em `1`, e o filtro do dono barra.
- **R7, a corrida (TOCTOU, *time of check to time of use*):** as duas requisições liam `PENDENTE`, passavam pela `transicao_valida` e gravavam; as duas recebiam 200 e valia a última. A versão mais grave é aprovar enquanto um item entra: o item podia cair num orçamento já aprovado. Correção: a trava da linha descrita acima, nas duas rotas que mudam o orçamento.

Saída final do script original (máquina do autor): 54 checagens, todas OK. Na migração para o pytest, o R7 passou a exigir, em cada rodada, exatamente um 200 e um 409.

### Varredura com ZAP e sqlmap

Depois da publicação, a API passou por duas ferramentas de ataque, rodadas da máquina do autor. Os scripts ficam em `exercicios/`, fora do Git: ferramenta de ataque não entra no repositório.

- **OWASP ZAP 2.17.0** (imagem Docker oficial, fixada por *digest* SHA-256): varredura passiva e ativa contra o contêiner local, lendo o `/openapi.json`.
- **sqlmap 1.10.11**: injeção de SQL nas rotas que recebem entrada do usuário, no nível máximo (`--level=5 --risk=3`).

| Rodada | Alvo | Resultado |
|---|---|---|
| ZAP passivo | contêiner local | 2 cabeçalhos de segurança ausentes (achado real, corrigido abaixo) |
| ZAP ativo (com token) | contêiner local | 0 falha; nenhuma rota devolveu 500; o schema recusou ~3.300 payloads com 422 |
| sqlmap `--level=5 --risk=3` | `/veiculos/{id}` e `/veiculos/placa/{placa}` | não injetável; ~10.000 payloads por campo, barrados por tipo ou tamanho antes do banco |
| ZAP passivo + sqlmap leve | URL pública | repetidos em produção (`--threads=1 --delay=1`), mesmos resultados |

**Achado e correção (cabeçalhos de segurança).** A resposta não trazia três cabeçalhos que o navegador usa para se proteger. Um middleware em `api/main.py` passou a adicioná-los em toda resposta:

| Cabeçalho | Para quê |
|---|---|
| `X-Content-Type-Options: nosniff` | o navegador não adivinha o tipo do conteúdo |
| `Cross-Origin-Resource-Policy: same-origin` | outro site não lê a resposta |
| `Strict-Transport-Security` | obriga HTTPS (vale em produção, que é HTTPS) |

Depois da correção, a varredura passiva (local e em produção) não aponta mais nada. Cobertos por `tests/test_cabecalhos.py`.

**O limite de tentativas como defesa visível:** durante a varredura ativa, as rotas de login e cadastro devolveram centenas de 429 — o limite bloqueou a própria ferramenta, como bloquearia um ataque de força bruta. A superfície de injeção (rotas autenticadas de leitura) não tem limite e foi testada à exaustão pelo sqlmap.

Nenhuma das ferramentas achou injeção de SQL, XSS ou rota que devolvesse 500. O relatório completo, com o cenário de cada ataque, as medições e os limites conhecidos, está em [`docs/seguranca.md`](docs/seguranca.md).

### Limitações conhecidas

| Limitação | Detalhe | Quando resolver |
|---|---|---|
| Limite de tentativas em memória | os contadores zeram quando a API reinicia e não são divididos entre processos: só vale com uma instância e um worker | S6 (armazenamento externo) |
| Quantidade de proxies | `PROXIES_CONFIAVEIS` precisa bater com a hospedagem: menor que o real, todos dividem o contador do proxy; maior, o cliente consegue forjar o IP | medido em 15/11/2026: 3 no Render; medir de novo se a hospedagem mudar |
| Bloqueio de conta alheia | quem sabe o e-mail de alguém consegue bloquear o login dessa pessoa por 15 minutos com 5 senhas erradas | aceito (custo do limite por e-mail) |
| Duas renovações ao mesmo tempo derrubam a sessão | é o custo da detecção de reuso sem tolerância (decisão D3); o app precisa renovar uma vez por vez | regra do app |
| Sem "sair de todos os aparelhos" | o logout fecha só a sessão do token; não há troca de senha que feche as outras | junto com a troca de senha |
| Versão web do app só em desenvolvimento | a lista `CORS_ORIGENS` de produção é vazia; um app publicado no navegador ainda não chama as rotas com token | depois do PR E do app |
| Na web, recarregar a página pede a senha | o token de renovação fica só na memória do navegador (decisão do Wellington, 18/12/2026) | aceito |
| Sair sem rede | o app mantém a sessão e pede para tentar de novo; não há "sair só deste aparelho" | quando o produto pedir |
| Placa não aparece no app | a API nunca devolve a placa (dado pessoal, lista branca do `VeiculoResposta`); na edição o campo começa vazio e só troca a placa se preenchido; não há como apagar a placa pelo app | aceito; apagar quando o produto pedir |
| Aprovação sem versão do orçamento | se o orçamento mudar em outro aparelho com a tela já aberta, "Aprovar" decide sobre o conteúdo novo, que o usuário não viu; a API não tem número de versão | quando houver uso em mais de um aparelho (mudança na API) |
| Oficinas sem editar nem apagar | a API não tem essas rotas | quando a API ganhar as rotas |
| Mensagens de validação da API em inglês | o formulário já confere as regras da API; se algo escapar, a mensagem do Pydantic aparece como veio | PR E do app |
| Pedidos do app sem tempo limite | se a rede travar sem cair, a tela fica esperando (o `fetch` não tem `AbortController`); num formulário, o "Voltar" do app fica bloqueado até o pedido terminar (o voltar do navegador ou do celular continua funcionando) | próximos PRs do app |
| API com erro contínuo ao abrir o app | com 5xx constante no `/usuarios/me`, o app mostra "Tentar de novo" e não oferece entrar com a senha (o que deixaria a sessão antiga aberta) | revisar com o app |
| Vulnerabilidades aceitas no npm | 5 avisos moderados no `glob` e no `minimatch`, usados pelo `@expo/fingerprint` (build) e pelo jest; dependem de padrões de arquivo controlados por quem ataca, e aqui os padrões vêm da configuração do repositório. A "correção" do npm rebaixaria o Expo para o SDK 52. Lista em `app/scripts/auditoria.mjs` | rever a cada atualização do Expo |
| Tipos do app escritos à mão | o `openapi-typescript` ainda não aceita o TypeScript 6; o `test_tipos_do_app.py` garante que os campos batem com a API | gerar quando o gerador aceitar o TypeScript 6 |
| Tokens de renovação usados ficam no banco até a sessão fechar | servem para reconhecer o reuso; uma sessão de 90 dias usada o tempo todo chega a milhares de linhas pequenas (uma a cada 15 minutos de uso). Sessões fechadas e vencidas só são apagadas no login seguinte da mesma conta; as de quem nunca mais entra ficam | limpeza periódica, se o volume crescer |
| Logout com o token de acesso vencido | dá 401 e não fecha a sessão; o app precisa renovar e repetir (ver "Para o app") | aceitar o token de renovação no corpo do logout, se o app pedir |
| Senha só com espaços | uma senha de 8 espaços é aceita | revisar |
| Mensagem do 409 do cadastro, do DELETE e da manutenção | supõem a causa sem checar; na manutenção, todo `IntegrityError` vira "já tem manutenção registrada" (hoje só a chave `UNIQUE` chega ali) | revisar quando outras tabelas apontarem para `veiculos` ou `manutencoes` ganhar restrição nova |
| Arredondamento do banqueiro | os subtotais usam o padrão `ROUND_HALF_EVEN` do Python: `5.005` vira `5.00`. Pode divergir 1 centavo do valor impresso pela oficina. Decisão do autor: manter | revisar |
| `data_emissao` sem piso | só barra datas futuras; uma data como `0001-01-01` é aceita | revisar |
| Tipo do item × grupo da categoria | nada impede um item `MAO_OBRA` com uma categoria de peça. Não é regra simples: "Alinhamento" é mão de obra numa categoria de suspensão | validação de entrada, depois |
| Duplicado por abreviação | a normalização ignora acentos e pontuação, mas não reconhece abreviações (`Bba d'água`) | revisar com dados reais |
| Teto de preço igual para todo veículo | a `precos_referencia` só se liga à categoria: para não dar falso alarme no Compass diesel, o teto fica folgado para o Gol (filtro de combustível: teto R$ 240 para peça de R$ 25 a 50) | etapa própria (coluna nova) |
| Unidade do item × unidade da faixa | o teto é por unidade (litro, frasco, jogo); se a oficina lançar "par" ou galão, a comparação sai errada | com dados reais (upload) |
| Faixas de preço são um retrato | pesquisadas em 05/11/2026 no varejo online; o fator 1,5 é decisão, não dado | fonte `HISTORICO`/`EXTERNO` |
| Orçamento decidido não muda | depois de aprovado ou recusado, um erro de digitação no orçamento ou num item não tem correção pela API (o histórico e a comparação com a comunidade usam esses valores) | aceito; revisar com o app |
| Oficina sem alteração nem exclusão | um nome digitado errado fica como está; nomes repetidos são aceitos | quando o produto pedir |
| Oficinas antigas sem dono | as 5 oficinas fictícias que já existiam continuam no banco sem dono, fora das listas; orçamentos antigos ainda apontam para elas e devolvem um `id_oficina` que não aparece no `GET /oficinas` (não há rota para ler o nome dela; o app precisa mostrar algo como "oficina não cadastrada") | limpeza manual, com autorização, se for preciso |
| Manutenção sem alteração nem `EM_ANDAMENTO` | nasce `CONCLUIDA` e não muda; um lançamento errado se corrige apagando e lançando de novo (D5) | revisar com o app |
| Km da manutenção sem orçamento não é conferido | o km lançado não é comparado com o do veículo nem com o histórico; um km maior que o do orçamento atual gera uma troca recente "há -500 km" | revisar com o app |
| Manutenção não atualiza o `km_atual` do veículo | o km do serviço fica só na manutenção | revisar com o app |
| `TROCA_RECENTE` lê os orçamentos aprovados, não as manutenções deles | usa a data e o km do orçamento, não os do serviço feito; só a manutenção sem orçamento entra com a própria data e km | etapa própria |
| Apagar a manutenção de um orçamento não muda a troca recente | o alerta lê o orçamento aprovado, então a troca continua contando; só apagar a manutenção sem orçamento tira a troca do alerta | revisar com o app |
| Paginação por deslocamento | se um item entra ou sai entre uma página e outra, a página seguinte repete ou pula um item; o app recarrega do começo depois de cadastrar ou apagar. Com o teto de 10 000 no `deslocamento`, uma lista acima de 10 100 itens não é lida até o fim | paginação por cursor, se as listas crescerem |
| Alterar veículo no instante em que ele é apagado | hipótese da revisão, não executada: o `PATCH /veiculos/{id}` lê o veículo sem trava; se a exclusão do veículo (ou da conta) terminar antes do `UPDATE`, o SQLAlchemy levanta `StaleDataError`, que vira 500. Já existia contra `DELETE /veiculos` | travar o veículo na leitura do `PATCH` (item próprio) |
| Exclusão sem volta e sem cópia | a conta some na hora; não há prazo de arrependimento nem exportação dos dados antes (portabilidade da LGPD) | exportação, quando o produto pedir |
| Dado apagado ainda nos backups | o histórico de restauração do Neon guarda o banco por alguns dias; uma conta apagada continua lá até esse prazo vencer | aceito; citar na política de privacidade |
| Sem limite de quantos registros uma conta cria | a paginação deixa cada leitura barata, mas uma conta ainda pode criar milhares de veículos, oficinas e orçamentos | limite por conta, antes de ter usuários reais |
| Migração sem teste no CI | o CI cria o banco pelo `schema.sql`; o `upgrade` só roda de verdade na subida do contêiner (testado à mão em cópia local: subir, descer, subir) | passo de migração no CI |
| Imagem antiga do diagrama | o `database/diagrama.png` continua no repositório, mas é do modelo original (mostra `alertas`, não mostra as mudanças das migrações) e saiu do README; o diagrama atual vem do `modelo.dbml` | depois do frontend |
| Categorias sem rota de cadastro | o cliente só escolhe entre as que já existem no banco (vêm do `catalogo.sql` e das migrações) | quando o produto pedir |
| Comunidade vazia no começo | a referência só aparece com 5 usuários do mesmo carro; até lá, só a faixa de mercado | com usuários reais |
| "Mesmo carro" pelo texto digitado | `Gol` e `Gol G5` não se juntam; o ano não entra | catálogo de modelos (tabela FIPE) |
| Mão de obra genérica sem comparação | "Mão de obra" e "Material de consumo/diversos" continuam sem referência. A tendência é o usuário escolher a categoria genérica, e não a de serviço; com o piso de 5 usuários por carro e categoria, a referência dos serviços vai demorar a aparecer | revisar com dados reais |
| Serviço agrupado por sistema | "Serviço: freios" junta serviços de preços diferentes (só pastilhas × pastilhas e discos); o mesmo vale para suspensão e elétrica | revisar com dados reais |
| Contas falsas mexem na referência | quem cria 5 contas e espera 30 dias define a mediana de um carro que ainda não tem usuários reais; com usuários reais, precisa de mais contas que eles. O cadastro só é limitado por IP | aceito; revisar com usuários reais (arredondar a mediana) |
| Contas falsas revelam um valor | com 4 contas falsas de mais de 30 dias e valores escolhidos, a mediana passa a ser o valor exato do 5º usuário (sem nome, oficina nem data) | aceito; ver `docs/seguranca.md` |
| Comparação sem índice | a marca e o modelo são normalizados na hora, em toda consulta | coluna normalizada quando o volume crescer |
| 429 fora do `/openapi.json` | 401, 404 e 409 já estão documentados; o 429 do cadastro e do login ainda não, e o fuzzing não confere o status code (`status_code_conformance`) | documentar o 429 e ligar a checagem no fuzzing |

### Laboratório de SQL Injection

A rota por placa recebe texto livre, por isso foi usada para estudar SQL Injection. Primeiro foi escrita, apenas localmente e sem commit, uma versão vulnerável que montava o SQL colando a placa no texto da consulta (f-string). Depois ela foi corrigida com parâmetro nomeado; hoje a consulta usa o model, que gera o parâmetro automaticamente (`WHERE veiculos.placa = :placa_1`).

| Placa enviada | Versão vulnerável (f-string) | Versão segura (`:placa`) |
|---|---|---|
| `QWE1A23` | 200, só o Gol | 200, só o Gol |
| `' OR '1'='1` | 200, **todos os veículos do banco** | 404 |
| `'` | 500, erro de sintaxe do PostgreSQL | 404 |

Na versão vulnerável, a aspa enviada fecha a aspa do código e o banco recebe `WHERE placa = '' OR '1'='1'`, condição verdadeira para todas as linhas. Com o parâmetro nomeado, o valor é enviado separado do comando e tratado só como dado: o ataque vira a busca por uma placa que não existe. A normalização com `strip().upper()` é só usabilidade; quem protege é o parâmetro.

Com o limite de 10 caracteres adicionado depois, `' OR '1'='1` (11 caracteres) passou a receber 422 antes de chegar ao banco. Os testes com ataques curtos, como `'OR 1=1--`, continuam mostrando a proteção do parâmetro.

## Protótipo em terminal

Antes da API, a lógica de cálculo e de alertas está sendo validada em um programa de terminal, sem banco de dados e sem bibliotecas externas.

O `exercicios/analisador_orcamento.py`:

- cadastra os itens de um orçamento (descrição, tipo, quantidade e valor unitário)
- valida a entrada: recusa texto no lugar de número, valores negativos, infinitos e tipo inexistente, e aceita vírgula como separador decimal
- calcula o total e separa peças de mão de obra, com o percentual de cada um
- gera três dos alertas planejados para a API:

| Alerta | Regra no protótipo |
|---|---|
| Mão de obra alta | Percentual de mão de obra acima do limite informado |
| Item duplicado | Mesma descrição lançada mais de uma vez, sem diferenciar maiúsculas nem espaços nas pontas |
| Valor zerado | Item com valor unitário igual a zero |

As funções de cálculo e de alertas recebem dados e devolvem dados, sem ler o teclado nem imprimir na tela. Assim, a mesma lógica pode ser reaproveitada na API, com os itens vindos do banco. Os valores usam `Decimal`, pelo mesmo motivo do `numeric(10,2)` no banco: evitar erro de arredondamento com dinheiro. Os tipos seguem os códigos do enum `tipo_item` (`PECA` e `MAO_OBRA`).

Para rodar (Python 3.10 ou superior):

```bash
python exercicios/analisador_orcamento.py
```

Exemplo com os itens do orçamento 3 do `seed.sql`, em que a bomba d'água foi lançada duas vezes (limite de mão de obra: 50%):

```
Orçamento total de: R$1900.00
Valor Peça: R$1450.00 (76.32%)
Valor Mão de obra: R$450.00 (23.68%)

ALERTA! Item duplicado: bomba d'água
```

## Estrutura do repositório

```
database/
 ├── schema.sql      estrutura: tipos, tabelas, índices e restrições
 ├── seed.sql        dados iniciais e de teste (fictícios)
 ├── catalogo.sql    catálogo do banco de produção (categorias e faixas de preço)
 ├── queries.sql     consultas de validação com o resultado esperado
 ├── modelo.dbml     código-fonte do diagrama (dbdiagram.io)
 └── diagrama.png    diagrama do modelo original (desatualizado; o atual vem do modelo.dbml)

api/
 ├── main.py         aplicação FastAPI, rotas e as dependências sessao_atual e usuario_atual
 ├── erros.py        resposta 422 sem ecoar o valor recebido, erro_422 (422 no formato da validação) e erro_429
 ├── database.py     conexão com o banco (lê DATABASE_URL do .env)
 ├── config.py       configuração do token (lê JWT_SECRET do .env), os limites de tentativas e os parâmetros da comparação
 ├── limite.py       contador de tentativas em memória, IP do cliente e o semáforo do argon2
 ├── registros.py    log dos erros do banco e do limite, sem dados pessoais
 ├── seguranca.py    hash de senha (argon2) e token (JWT)
 ├── enums.py        enums compartilhados (combustível, grupo, status, tipo de item, fonte de preço, tipo e severidade de alerta, tipo e status de manutenção)
 ├── alertas.py      regras puras dos alertas do orçamento
 ├── comparacao.py   regras puras da comparação com a comunidade (mediana por usuário, mínimo de usuários)
 ├── formatos.py     formatação de valores em reais e contagem de meses
 ├── regras.py       regras de negócio puras (anos, combustível × cilindrada, data de emissão, subtotal, total, transição de status, data e km da manutenção e janela de meses)
 ├── models.py       models de usuário, veículo, oficina, categoria, orçamento, item, manutenção e preço de referência (SQLAlchemy), espelho das tabelas
 └── schemas.py      schemas Pydantic de entrada e de resposta

alembic/
 ├── env.py          configuração: lê a DATABASE_URL e o model
 └── versions/       migrações, em ordem

tests/
 ├── conftest.py     trava do banco, client, fábrica de dados e limpeza
 ├── apoio.py        constantes e funções comuns (tokens forjados, consultas ao banco)
 └── test_*.py       testes por assunto (ver Testes automatizados)

.github/workflows/
 ├── ci.yml          GitHub Actions: ruff, pytest com PostgreSQL de serviço, segurança (pip-audit + gitleaks) e imagem (trivy)
 └── dependabot.yml  atualizações semanais de dependências e actions

app/                 app Expo (TypeScript)
 ├── src/app/         telas (expo-router): login, cadastro, início (veículos), veículo, oficinas
 ├── src/dados/       paginação, id da URL, envio único e lista paginada
 ├── src/veiculos/    formulário de veículo (src/oficinas/: de oficina)
 ├── src/sessao/      cliente da API com a renovação em fila única, cofre do token e o contexto da sessão
 ├── src/api/         tipos da API e erros
 ├── testes/          testes do jest
 └── scripts/         auditoria do npm com a lista de vulnerabilidades aceitas

exercicios/
 └── analisador_orcamento.py   protótipo em terminal do cálculo e dos alertas

Dockerfile           imagem da API (dois estágios, usuário não root)
.dockerignore        lista branca do que entra na imagem
compose.yaml         API + PostgreSQL para rodar localmente
requirements.txt     dependências da API com as versões fixadas
requirements_dev.txt dependências de desenvolvimento (ruff, pytest, Schemathesis, pre-commit); inclui o requirements.txt
pyproject.toml       configuração do pytest, da cobertura e do ruff
.pre-commit-config.yaml  ganchos de commit: ruff e gitleaks
.gitleaks.toml       regras do gitleaks (padrão + URL com senha)
.env.example         modelo das variáveis de ambiente (copiar para .env)
alembic.ini          configuração do Alembic (sem senha)
```

## Roadmap

- [x] Modelagem do banco de dados
- [x] Protótipo em terminal do cálculo e dos alertas
- [x] API: CRUD de veículos (consultar, cadastrar, alterar, apagar)
- [x] API: cadastro de usuário, login (hash argon2 + JWT) e dono do veículo
- [x] Sessão: token de renovação com rotação e detecção de reuso, logout com revogação imediata
- [x] API: orçamentos e itens, com dono pelo veículo e total calculado
- [x] API: aprovar ou recusar orçamento
- [x] API: corrigir e apagar orçamento e item `PENDENTE`
- [x] API: oficinas privadas por usuário, listagens (veículos, orçamentos com total, oficinas), `GET /usuarios/me` e 401/404/409 no `/openapi.json`
- [x] Histórico de manutenções (a partir do orçamento aprovado)
- [x] Manutenção sem orçamento (histórico de antes do app, alimenta a troca recente) e exclusão de manutenção
- [x] Paginação nas listagens (`limite` e `deslocamento`)
- [x] Exclusão da conta (`DELETE /usuarios/me`): senha no corpo, limite por conta, todos os dados numa transação
- [x] Tabela `alertas` sem uso removida por migração (os alertas são calculados a cada consulta)
- [ ] Upload do orçamento e extração automática dos itens por IA (planejada)
- [x] Rota `/` de status (nome e versão da API)
- [x] Motor de alertas: alertas calculados a partir dos itens (mão de obra, duplicado, valor zerado)
- [x] Motor de alertas: troca recente e preço acima da referência
- [x] Comparador: preço de cada item contra a mediana da comunidade e a faixa de mercado
- [x] Categorias de mão de obra por serviço (para comparar a mão de obra)
- [x] Testes automatizados (pytest) e CI (GitHub Actions)
- [x] Segurança do pipeline (pre-commit, gitleaks, pip-audit, fuzzing)
- [x] Deploy (Render + Neon)
- [x] App Expo: base, cadastro, login, logout e sessão (renovação em fila única), CORS por origem para o app web em desenvolvimento
- [x] App Expo: veículos (lista paginada, cadastrar, editar, apagar) e oficinas (lista e cadastro)
- [x] App Expo: orçamentos, itens, alertas, comparação de preços, aprovação e recusa
- [ ] App Expo: manutenções e conta
- [ ] Versão web do app em produção

## Autor

Wellington Strehle — projeto pessoal de estudo e portfólio.

© 2026 Wellington Strehle. Todos os direitos reservados. O código está público para avaliação do portfólio; copiar, redistribuir ou usar comercialmente depende de autorização do autor.
