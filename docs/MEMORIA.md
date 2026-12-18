# Memória técnica

## Auth e sessão

- **Fato (16/12/2026):** cada login abre uma linha em `sessoes`; o JWT leva o `sid` (inteiro, obrigatório). `sessao_atual` (`api/main.py`) busca a sessão com id **e** dono no `WHERE` e confere `sessao_aberta` (`api/regras.py`); `usuario_atual` só repassa o id. Logout e reuso preenchem `revogada_em` e derrubam o token de acesso na hora.
- **Fato:** o token de renovação é `secrets.token_urlsafe(32)` (43 caracteres); o banco guarda só o SHA-256 (`tokens_renovacao.hash`, `UNIQUE`). A renovação trava a **sessão** (`FOR UPDATE`) antes de ler o token: sem a trava, a rajada de 2 renovações passa as duas.
- **Armadilha (16/12/2026):** ordem de travas. `FOR UPDATE` num `select(TokenRenovacao, Sessao).join(...)` trava o token antes da sessão; o login que apaga sessão trava a sessão e depois o token (cascata). Ordens opostas deram deadlock reproduzido (`test_renovacao_enquanto_o_login_apaga_a_sessao`). Regra: quem mexe em sessão e token trava a sessão primeiro.
- **Armadilha:** `pg_stat_activity` é uma foto fixa dentro da transação; teste que espera um bloqueio precisa de transação nova a cada leitura (`rollback()` no laço de `esperar_bloqueio`).
- **Fato:** prazos em `api/config.py` (`SESSAO_DIAS_SEM_USO`, `SESSAO_DIAS_MAXIMO`, `SESSOES_POR_USUARIO`, `JWT_EXPIRA_EM_MINUTOS = 15`). O `CHECK ck_sessoes_prazos` (`expira_em <= expira_maximo_em`) torna redundante conferir o teto na leitura; o teto vale só em `prazo_sem_uso`, na renovação.
- **Armadilha:** o fuzzing (`tests/test_fuzz.py`) exclui `/logout`: com o token do dono, o fuzzer fecharia a sessão e o resto da rodada viraria 401.
- **Armadilha:** o `login_seed` abre sessões para usuários do seed, que não são apagados; a fixture apaga essas sessões no fim. O detector de lixo conta `sessoes` e `tokens_renovacao`.
- **Armadilha:** a `fabrica.usuario()` já faz um login, então toda conta de teste nasce com uma sessão aberta; teste que conta sessões precisa considerar essa.

## Limite de tentativas

- **Fato (17/12/2026):** a exclusão de conta conta por conta (`("exclusao-conta", id_usuario)`, 5 em 15 minutos), registrada na entrada como as outras; o 429 sai antes do argon2. Toda janela nova entra no `JANELA_MAXIMA` de `api/limite.py`, senão a varredura apaga momentos ainda válidos.
- **Armadilha:** a fixture `limite_folgado` (`tests/conftest.py`) sobe todo limite de `api.main` para 10 000; limite novo precisa entrar na lista dela, e o teste do limite baixa de volta com `monkeypatch`.

## Posse de dados (IDOR)

- **Fato:** o dono do orçamento e da manutenção vem do veículo. Toda rota de orçamento passa por `buscar_orcamento_do_usuario` (`api/main.py`), que amarra orçamento, veículo da URL e dono numa consulta só.
- **Fato:** listagem de veículo alheio devolve 404, não lista vazia (lista vazia confirmaria que o veículo existe). Padrão em `get_manutencoes`.
- **Fato:** consultas internas filtram pelo objeto já validado (`orcamento.id_veiculo`, `veiculo.id`), nunca pelo id da URL.
- **Fato (17/12/2026):** item é buscado pelo id **e** pelo orçamento já validado (`buscar_item_do_orcamento`, `api/main.py`); o id de um item de outro orçamento, até do mesmo dono, dá 404 `Item não encontrado.`. Ordem nas rotas de item: 404 do orçamento → 404 do item → 409 → 422.
- **Fato (17/12/2026):** `PATCH`/`DELETE` de orçamento e de item travam só a linha do orçamento (`travar=True`), como o `POST` de item e a aprovação; não travam o veículo, então a ordem continua veículo → orçamento (exclusão de conta) sem ciclo. Cada trava tem teste de corrida em `test_orcamento_edicao.py` (mudança no meio da aprovação dá 409; item no meio da exclusão do orçamento dá 404).
- **Fato (17/12/2026):** `transicao_valida(atual, None)` exige `PENDENTE`: o `PATCH` de orçamento usa a mesma regra para correção sem mudar o status. A correção e a decisão vão no mesmo `commit`; aprovar sem item dá 409 antes de qualquer campo ser aplicado (a checagem do item vem logo depois da transição, para manter a ordem 409 → 422 e não disparar `autoflush` fora do `try` do `commit`; achado da revisão independente).
- **Fato (17/12/2026):** `DELETE /usuarios/me` apaga a conta sem migração (`apagar_dados_da_conta`, `api/main.py`). Ordem das travas: usuário (`FOR UPDATE`) → veículos → orçamentos; depois apaga manutenções → itens → orçamentos → veículos → oficinas → usuário (sessões e tokens por `CASCADE`). Cada trava tem um teste de corrida em `test_exclusao_conta.py` que dá 409 sem ela (cadastro concorrente comitado entre o `DELETE` dos filhos e o do pai quebra a chave estrangeira).
- **Fato (17/12/2026):** os gatilhos de chave estrangeira disparam pelo nome (`RI_ConstraintTrigger_c_<oid>`), então a ordem em que o `INSERT` de orçamento trava veículo e oficina depende da ordem de criação das FKs (no `bdrevisa_teste`: veículo antes; no Neon não foi consultado). Para não depender disso, `orcamento_criar` trava o veículo já na consulta (`FOR KEY SHARE`); a exclusão trava o veículo antes de apagar a oficina, e a ordem fica igual dos dois lados (achado da revisão independente, teste `test_orcamento_trava_o_veiculo_antes_da_oficina`).
- **Fato (17/12/2026):** a tabela `alertas` saiu (migração `b7e3c1d9a5f2`), junto com o `ALERTAS_ANTIGOS` de `apagar_dados_da_conta` e o `ALERTAS` de `test_exclusao_conta.py`. Manter qualquer `DELETE` na tabela derruba 9 testes da exclusão (mutação medida).
- **Armadilha (17/12/2026):** mutação que tira o filtro de dono de um `DELETE` pode **comitar** e apagar o seed do `bdrevisa_teste` (aconteceu com "orçamentos de qualquer veículo": sem pais bloqueando, apagou 14 orçamentos, 61 itens e 7 manutenções). Recriar o banco de teste do `schema.sql` + `seed.sql` num banco novo e trocar o nome; mutação de filtro de dono só onde a chave estrangeira garante o `rollback`.
- **Armadilha (17/12/2026):** com a exclusão de conta, o login pode conferir a senha de uma conta que some antes de abrir a sessão; `abrir_sessao` devolve `None` e o login responde 401 (antes, `IntegrityError` → 500).
- **Fato (16/12/2026):** oficina tem dono (`oficinas.id_usuario`). O `POST` de orçamento busca a oficina com id **e** dono no mesmo `WHERE` e grava `oficina.id`; alheia, sem dono e inexistente dão o mesmo 422. Ordem 404 (veículo) → 422 (oficina).
- **Fato:** oficina sem dono (`id_usuario` nulo) nunca casa com o token, então fica fora da lista e de orçamento novo sem precisar apagar nada. Orçamentos antigos ligados a ela continuam funcionando (`TestOrcamentoComOficinaSemDono`).

## Orçamentos e alertas

- **Fato:** o orçamento nasce `PENDENTE`; `APROVADO` e `RECUSADO` são finais (`transicao_valida` em `api/regras.py`).
- **Fato:** a manutenção nasce de um orçamento `APROVADO`, uma por orçamento (`UNIQUE` em `manutencoes.id_orcamento`). Aprovar não cria a manutenção: data e km do serviço só existem depois dele.
- **Fato:** ordem das respostas nas rotas de escrita: 404 (posse) → 409 (estado) → 422 (coerência com dados do banco). Assim o intruso não descobre o estado de um orçamento alheio.
- **Fato (mutação de 04/12/2026):** na criação da manutenção, a checagem prévia de repetida e a trava `with_for_update` são redundantes com a `UNIQUE`; nenhum teste cai ao tirar só uma delas. Tirar a trava **e** o tratamento do `IntegrityError` derruba a rajada.
- **Fato:** o "comparador" é a comparação de cada item com a **comunidade** (outros usuários, mesmo carro, mesma categoria), não entre orçamentos do próprio usuário. Regras em `api/comparacao.py`; parâmetros (`MINIMO_USUARIOS_COMUNIDADE`, `MESES_COMUNIDADE`, `CATEGORIAS_SEM_COMPARACAO`) em `api/config.py`.
- **Armadilha:** normalizar texto no SQL exige `lower()` com collation `und-x-icu`; com a collation `C`, o teste com `FÍAT` e `GÓL` cai (mutação medida em 05/12/2026). `translate` tira os acentos sem precisar da extensão `unaccent`.
- **Armadilha:** teste em que alguém não pode contar por outro motivo (o próprio dono, pendente, fora da janela) precisa de conta antiga (`envelhecer` em `test_comparacao_api.py`); com conta nova ele passaria só pela idade e não provaria nada (mutações refeitas em 06/12/2026).
- **Armadilha:** teste que depende de dados de vários usuários usa um modelo de carro único por teste (`modelo_unico` em `test_comparacao_api.py`), senão o seed e outros testes entram na mediana.
- **Fato:** as categorias de serviço (31 a 40, grupo `SERVICOS`) não têm intervalo de km nem de meses, para não disparar `TROCA_RECENTE` pela mão de obra (o alerta vem da peça), e não têm faixa `MANUAL`.
- **Hipótese:** o `TROCA_RECENTE` ficaria mais preciso lendo a data e o km das manutenções em vez dos orçamentos aprovados. Não medido.

## Catálogo e CORS

- **Fato (16/12/2026):** o `catalogo.sql` só tem categorias e faixas de preço; oficina é cadastrada pelo usuário (`POST /oficinas`). No `seed.sql` cada usuário tem cópias próprias das 5 oficinas (ids 1-5, 6-10, 11-15).

- **Fato:** ordem de texto usa collation explícita `und-x-icu` (`GET /categorias`), para dar o mesmo resultado no Windows e no CI.

## Banco/Alembic

- **Fato (09/12/2026):** o `schema.sql` cria a `alembic_version` com a última migração; todo banco criado por ele (compose, CI, banco novo à mão) já nasce na versão certa. O `bdrevisa_teste` local já tinha a tabela: migração nova entra nele com `alembic upgrade head`; se faltar a tabela, `alembic stamp <versão anterior>` antes.
- **Fato:** migração de dados com ids fixos termina com `setval` da sequência; sem ele, depois de descer e subir, a próxima linha colide com um id fixo (mutação medida em 06/12/2026, `8328f58c2cce`). As mesmas linhas vão para o `seed.sql` e o `catalogo.sql`, e o `tests/test_categorias.py` confere migração × banco × seed.
- **Armadilha:** migração nova exige trocar também a versão no `INSERT INTO "alembic_version"` do fim do `schema.sql`; o `tests/test_migracoes.py` cai se esquecer (mutação medida em 09/12/2026). Sem a versão, o `upgrade head` da subida do contêiner refaz as migrações num banco novo e falha (`DuplicateObject` na `ck_manutencoes_km`, reproduzido em 09/12/2026). Não resolver com `stamp` automático no contêiner: esconderia um banco de produção sem versão e pularia migrações.
- **Fato:** o contêiner roda `alembic upgrade head` na subida, então a migração vai para o Neon no deploy do merge.
- **Fato:** restrição criada por migração leva nome explícito (`ck_manutencoes_km`), igual no `schema.sql`, para o `downgrade` conseguir apagá-la.
- **Armadilha:** o PostgreSQL local é 18; o CI usa 16. O 18 lista os `NOT NULL` como restrições (`contype = 'n'`, nomes `<tabela>_<coluna>_not_null`); consulta em `pg_constraint` que deve dar o mesmo resultado nos dois filtra o `contype`.
- **Fato (16/12/2026):** `434945a6f06e` cria `sessoes` e `tokens_renovacao` com nomes explícitos e `ON DELETE CASCADE` nas duas chaves; o `downgrade` apaga as tabelas (todo mundo entra de novo). Testada subindo, descendo e subindo numa cópia do `bdrevisa_teste`, e comparada com um banco novo do `schema.sql` (colunas, restrições e índices iguais).
- **Fato (16/12/2026):** `8cc678661fb5` cria `oficinas.id_usuario` com nomes explícitos (`fk_oficinas_id_usuario`, `ix_oficinas_id_usuario`) iguais no `schema.sql`; o `test_migracoes.py` confere os nomes no banco e no texto da migração. O `downgrade` perde o dono das oficinas (as linhas ficam).
- **Fato (17/12/2026):** `b7e3c1d9a5f2` apaga a tabela `alertas` e os tipos `tipo_alerta` e `severidade_alerta`; o `downgrade` recria a tabela vazia com os nomes que o PostgreSQL deu no `schema.sql` antigo (`alertas_pkey`, `alertas_id_orcamento_fkey`, `alertas_id_item_fkey`, `alertas_id_orcamento_idx`), conferidos no `bdrevisa_teste` (no Neon não foram consultados). Testada subindo, descendo e subindo numa cópia com os 12 alertas do seed; o `pg_dump -s` do banco migrado é igual ao de um banco novo do `schema.sql`. Os enums Python `TipoAlertaEnum` e `SeveridadeAlertaEnum` continuam (definem a resposta da rota de alertas), sem par no banco; o `test_enums.py` não os confere mais.
- **Armadilha (17/12/2026):** a migração roda na subida do contêiner novo, enquanto o antigo ainda atende. Migração que apaga algo que o código antigo usa abre uma janela de segundos com 500 nas rotas que tocam nisso (na `b7e3c1d9a5f2`: `DELETE /usuarios/me`, sem perda de dados, porque a transação é desfeita). Testar em produção só depois do "Deploy live"; com usuários reais, tirar o uso do código num deploy e a tabela no seguinte. Achado da revisão independente.
- **Hipótese (17/12/2026, não medida):** `DROP TABLE` de uma tabela com chave estrangeira também trava as tabelas apontadas (aqui `orcamentos` e `itens_orcamento`) para remover os gatilhos; sem `lock_timeout`, uma transação longa da instância antiga faria a migração esperar e enfileirar as consultas. Em migração de tabela muito usada, considerar `SET lock_timeout`.
- **Fato (17/12/2026):** depois da `b7e3c1d9a5f2`, o `alembic check` não propõe apagar tabelas, mas ainda propõe apagar índices e comentários e refazer as chaves estrangeiras (o model não descreve índices, comentários nem `DEFERRABLE`). Migração continua à mão.
- **Fato:** para testar com o seed novo sem apagar nada, o `bdrevisa_teste` antigo foi renomeado (`ALTER DATABASE ... RENAME`) e um novo foi criado do `schema.sql` + `seed.sql`.

## Deploy (Docker/Render/Neon)

## Testes/CI

- **Fato (confirmado de novo em 17/12/2026):** duas execuções de pytest ao mesmo tempo no `bdrevisa_teste` dão **falso alarme**: o detector de lixo (`banco_sem_lixo` no `conftest.py`) conta as tabelas inteiras, e o `esperar_bloqueio()` (`tests/apoio.py`) conta as esperas de trava do banco inteiro pelo `pg_stat_activity`, então os testes de corrida também se confundem. Interromper uma execução no meio deixa dados da `fabrica` sem apagar (conferir as contagens do seed depois). Regra: uma execução por vez; revisor independente não roda pytest enquanto a suíte ou as mutações estiverem rodando.
- **Armadilha (17/12/2026):** `monkeypatch.setattr(Session, "commit", ...)` seguido de `monkeypatch.undo()` no corpo do teste: se a requisição levantar exceção, o `undo` não roda e a limpeza da `fabrica` tenta o `commit` ainda trocado, deixando lixo. Usar `with monkeypatch.context() as m:` (`test_erro_do_banco_nao_vira_500` em `tests/test_orcamento_edicao.py`).
- **Armadilha (16/12/2026):** teste que grava pelo `login_seed` ou fora da `fabrica` deixa lixo **quando a defesa é removida na mutação** (o 201 inesperado nunca é apagado) e contamina as mutações seguintes. Apagar o que foi criado antes do `assert` e registrar na `fabrica` tudo que ela cria (`criar_oficina` guarda o id).
- **Armadilha (17/12/2026):** teste que importa o valor de `api/config.py` (ex.: `PAGINA_PADRAO`) muda junto com a mutação do próprio valor e não pega nada. Número que é contrato documentado fica escrito no teste (`tests/test_paginacao.py`: 50, 100, 10 000).
- **Armadilha (17/12/2026):** ordem sem desempate passa nos testes se nenhum caso tem a chave repetida; o `ORDER BY` com `LIMIT` do PostgreSQL não é estável. Teste de paginação precisa de linhas com a mesma chave (oficinas de mesmo nome).
- **Fato:** `contar_consultas()` (`tests/apoio.py`) conta os comandos SQL de um trecho; usado para provar que a lista de orçamentos não faz N+1.
- **Armadilha:** mutação que acrescenta código depois da defesa não quebra nada; trocar o trecho da defesa em si.
- **Fato:** arquivo novo criado pelo Claude Code sai em LF; converter para CRLF antes do commit.
- **Armadilha:** o `sed -i` do Git Bash grava o arquivo em LF (tira o CRLF do arquivo inteiro). Editar arquivo CRLF com Python lendo e gravando bytes.
- **Fato:** o `ruff` fica na mesma versão no `requirements_dev.txt`, no CI e no pre-commit; o Dependabot sobe só o primeiro e precisa ser revertido ou alinhado nos três.

## App mobile

## Decisões

- **17/12/2026 (Fase 5):** D1 três PRs na ordem: tirar a tabela `alertas` (migração), alterar e apagar orçamento e item `PENDENTE` (sem migração), manutenção sem orçamento (migração); D2 o PR 1 apaga a tabela `alertas` em produção (autorizado; 0 linhas contadas no Neon em 17/12); D3 o mesmo `PATCH` do orçamento aceita `id_oficina`, `data_emissao` e `km` além do `status`, e corrigir e aprovar na mesma requisição é permitido; D4 manutenção sem orçamento guarda data, km, tipo, descrição (até 255) e de 1 a 20 categorias trocadas, sem valor e sem oficina, e entra no `TROCA_RECENTE`; D5 `DELETE` de manutenção (dos dois tipos), sem `PATCH`; D6 alterar e apagar oficina e a trava do `PATCH` de veículo ficam fora (depois do frontend, se o app pedir). Backup no Neon antes do merge dos PRs 1 e 3. Decisões do Wellington, seguindo as recomendações.

- **16/12/2026 (Fase 4):** D1 paginação por `limite` (1 a 100, padrão 50) e `deslocamento` (0 a 10 000), resposta continua lista; D2 `DELETE /usuarios/me` pede a senha no corpo; D3 senha errada dá 403, com limite de 5 por conta; D4 exclusão imediata e definitiva; D5 esta é a Fase 4 e a antiga (alterar e apagar orçamento pendente, manutenção sem orçamento, tirar `alertas`) vira a Fase 5, com o frontend depois; D6 contas smoke-fase2 apagadas pelo Wellington no SQL Editor do Neon, com roteiro (contagem antes, `ROLLBACK` de ensaio); D7 regra do gitleaks para `*_SENHA=`; D8 exclusão testada em produção com conta temporária criada e apagada na mesma rodada. Decisões do Wellington, seguindo as recomendações. A paginação inclui também `GET /veiculos/{id}/manutencoes`, que cresce do mesmo jeito.

- **16/12/2026 (Fase 3):** D1 sessão fecha com 30 dias sem uso e teto de 90 dias; D2 token de acesso de 15 min; D3 reuso de token de renovação fecha a sessão sem tolerância (o app renova uma vez por vez); D4 até 10 sessões por conta, a 11ª fecha a mais antiga; D5 "sair de todos os aparelhos" fica para a troca de senha. Decisões do Wellington, seguindo as recomendações.

- **16/12/2026:** oficina privada por usuário; oficinas sem dono fora da lista e de orçamentos novos; oficinas fictícias fora do `catalogo.sql`; listagens sem paginação (paginadas na Fase 4). Decisões do Wellington, seguindo as recomendações.

- **05/12/2026:** comparação com a comunidade: marca e modelo normalizados + combustível; categoria e valor unitário; só aprovados de 24 meses; mínimo de 5 usuários; mediana com um valor por usuário; sem dados, a faixa `MANUAL`; nada de orçamento fictício. Categorias de mão de obra por serviço ficam para o item seguinte. Decisão do Wellington, seguindo as recomendações.

- **06/12/2026:** categorias de mão de obra por serviço: 10 categorias "Serviço: ..." por sistema do carro (ids 31 a 40), grupo `SERVICOS`, sem intervalo e sem faixa de mercado; "Mão de obra" e "Material de consumo/diversos" continuam genéricas e fora da comparação; itens antigos não são reclassificados. Comparação com a comunidade só com contas de mais de 30 dias (idade contada na hora da consulta, para o histórico de quem acabou de entrar contar depois). Decisões do Wellington.

- **04/12/2026:** manutenção só a partir de orçamento aprovado, por rota própria; manutenção sem orçamento fica para depois (o banco exige `id_orcamento`). Decisão do Wellington, seguindo a recomendação.
