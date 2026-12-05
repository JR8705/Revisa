# Memória técnica

## Auth e sessão

## Limite de tentativas

## Posse de dados (IDOR)

- **Fato:** o dono do orçamento e da manutenção vem do veículo. Toda rota de orçamento passa por `buscar_orcamento_do_usuario` (`api/main.py`), que amarra orçamento, veículo da URL e dono numa consulta só.
- **Fato:** listagem de veículo alheio devolve 404, não lista vazia (lista vazia confirmaria que o veículo existe). Padrão em `get_manutencoes`.
- **Fato:** consultas internas filtram pelo objeto já validado (`orcamento.id_veiculo`, `veiculo.id`), nunca pelo id da URL.

## Orçamentos e alertas

- **Fato:** o orçamento nasce `PENDENTE`; `APROVADO` e `RECUSADO` são finais (`transicao_valida` em `api/regras.py`).
- **Fato:** a manutenção nasce de um orçamento `APROVADO`, uma por orçamento (`UNIQUE` em `manutencoes.id_orcamento`). Aprovar não cria a manutenção: data e km do serviço só existem depois dele.
- **Fato:** ordem das respostas nas rotas de escrita: 404 (posse) → 409 (estado) → 422 (coerência com dados do banco). Assim o intruso não descobre o estado de um orçamento alheio.
- **Fato (mutação de 04/12/2026):** na criação da manutenção, a checagem prévia de repetida e a trava `with_for_update` são redundantes com a `UNIQUE`; nenhum teste cai ao tirar só uma delas. Tirar a trava **e** o tratamento do `IntegrityError` derruba a rajada.
- **Fato:** o "comparador" é a comparação de cada item com a **comunidade** (outros usuários, mesmo carro, mesma categoria), não entre orçamentos do próprio usuário. Regras em `api/comparacao.py`; parâmetros (`MINIMO_USUARIOS_COMUNIDADE`, `MESES_COMUNIDADE`, `CATEGORIAS_SEM_COMPARACAO`) em `api/config.py`.
- **Armadilha:** normalizar texto no SQL exige `lower()` com collation `und-x-icu`; com a collation `C`, o teste com `FÍAT` e `GÓL` cai (mutação medida em 05/12/2026). `translate` tira os acentos sem precisar da extensão `unaccent`.
- **Armadilha:** teste que depende de dados de vários usuários usa um modelo de carro único por teste (`modelo_unico` em `test_comparacao_api.py`), senão o seed e outros testes entram na mediana.
- **Hipótese:** o `TROCA_RECENTE` ficaria mais preciso lendo a data e o km das manutenções em vez dos orçamentos aprovados. Não medido.

## Catálogo e CORS

- **Fato:** ordem de texto usa collation explícita `und-x-icu` (`GET /categorias`), para dar o mesmo resultado no Windows e no CI.

## Banco/Alembic

- **Fato:** o `bdrevisa_teste` local é criado pelo `schema.sql` e não tem `alembic_version`; para aplicar uma migração nova nele: `alembic stamp <versão anterior>` e `alembic upgrade head`.
- **Fato:** o contêiner roda `alembic upgrade head` na subida, então a migração vai para o Neon no deploy do merge.
- **Fato:** restrição criada por migração leva nome explícito (`ck_manutencoes_km`), igual no `schema.sql`, para o `downgrade` conseguir apagá-la.
- **Armadilha:** o PostgreSQL local é 18; o CI usa 16.

## Deploy (Docker/Render/Neon)

## Testes/CI

- **Fato:** o detector de lixo (`banco_sem_lixo` no `conftest.py`) conta as tabelas inteiras: duas execuções de pytest ao mesmo tempo no mesmo banco dão falso "lixo".
- **Fato:** arquivo novo criado pelo Claude Code sai em LF; converter para CRLF antes do commit.
- **Fato:** o `ruff` fica na mesma versão no `requirements_dev.txt`, no CI e no pre-commit; o Dependabot sobe só o primeiro e precisa ser revertido ou alinhado nos três.

## App mobile

## Decisões

- **05/12/2026:** comparação com a comunidade: marca e modelo normalizados + combustível; categoria e valor unitário; só aprovados de 24 meses; mínimo de 5 usuários; mediana com um valor por usuário; sem dados, a faixa `MANUAL`; nada de orçamento fictício. Categorias de mão de obra por serviço ficam para o item seguinte. Decisão do Wellington, seguindo as recomendações.

- **04/12/2026:** manutenção só a partir de orçamento aprovado, por rota própria; manutenção sem orçamento fica para depois (o banco exige `id_orcamento`). Decisão do Wellington, seguindo a recomendação.
