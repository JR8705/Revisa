# Segurança do Revisa

Este documento reúne o trabalho de segurança feito na API do Revisa: o que foi atacado, o que apareceu, o que foi corrigido e qual teste garante que a correção continua no lugar.

## Introdução

O Revisa é uma API (FastAPI + PostgreSQL) para registrar veículos e orçamentos de oficina. Ela gera alertas sobre cobranças suspeitas, como preço acima da referência, item duplicado ou troca recente da mesma peça. A regra central de segurança é simples: **cada usuário só vê e altera os próprios dados**.

**Para quem é este documento:** alguém técnico que não acompanhou o projeto. Não é preciso ler o código; os nomes de arquivos e funções aparecem para quem quiser conferir.

**Como cada seção está organizada:**

1. **Cenário:** o que um atacante tentaria.
2. **O que foi feito:** o teste, a ferramenta ou a medição, com o resultado.
3. **Defesa:** o que barra o ataque e por quê.
4. **Garantia:** o teste automatizado que falha se a defesa for removida.

**Ambientes:**

| Ambiente | O que é | Usado para |
|---|---|---|
| Testes | PostgreSQL recriado do `schema.sql` + `seed.sql`, igual ao CI | pytest (1255 testes), fuzzing, mutações |
| Contêiner local | Docker Compose (API + PostgreSQL) na máquina do autor | varredura pesada (ZAP ativo, sqlmap no nível máximo) |
| Produção | Render (contêiner) + Neon (PostgreSQL gerenciado), planos gratuitos | medição dos proxies, varredura leve |

**Mutação**, termo que aparece em várias seções: quebrar a defesa de propósito no código, rodar os testes e confirmar que algum falha; depois desfazer. Se nenhum teste cai, o teste não estava protegendo nada.

## Resumo dos achados

**Defeitos reais encontrados e corrigidos.** A gravidade é avaliação do projeto, considerando uma API pública com dados de usuários.

| Achado | Gravidade | Como foi achado | Correção | Quando |
|---|---|---|---|---|
| Rajada de 30 logins passava pelo limite de 5 (TOCTOU) e levava o processo a ~2 GB | 🔴 Alta | teste de rajada | checar e registrar na mesma trava + semáforo do argon2 | PR #8 |
| Corrida aprovar × recusar: os dois pedidos venciam, e um item podia entrar num orçamento já aprovado | 🔴 Alta | red team da aprovação | trava da linha (`FOR UPDATE`) | 01/11/2026 |
| Renovação × login que apaga sessão: travas em ordem oposta (deadlock → 500) | 🟠 Média (achado antes de publicar) | revisão independente, reproduzido por teste | sessão travada antes do token nos dois | Fase 3, antes do merge |
| Byte nulo em campo de texto → 500 | 🟠 Média | fuzzing (Schemathesis) | tipo `Texto` | PR #4 |
| `Infinity`/`NaN` cru no JSON → 500 | 🟠 Média | red team da aprovação | erro de validação sem ecoar a entrada | 01/11/2026 |
| Id acima do limite do `INTEGER` → 500 | 🟠 Média | red team da aprovação | `IdCaminho` com teto | 01/11/2026 |
| As regras padrão do gitleaks não pegavam URL de banco com senha | 🟠 Média | commit de teste | regra própria `url-com-senha` | PR #4 |
| 2 bibliotecas com CVE publicada | 🟠 Média | pip-audit | versões atualizadas | PR #9 |
| 7 vulnerabilidades HIGH no `pip` embutido na imagem | 🟠 Média | trivy | `pip` fora da imagem final | PR #9 |
| Exclusão da conta × login e × criação de orçamento: 500 por chave estrangeira e deadlock possível pela ordem dos gatilhos | 🟡 Baixa (achado antes de publicar) | plano da rota e revisão independente; o do login reproduzido por teste | login confere a conta depois da trava; orçamento trava o veículo na consulta | Fase 4, antes do merge |
| Erro 422 das regras fora do formato prometido no contrato | 🟡 Baixa | fuzzing | `erro_422` no formato padrão | PR #4 |
| Cabeçalhos de segurança ausentes | 🟡 Baixa | ZAP passivo | middleware de cabeçalhos | PR #14 |

**Defesas verificadas, sem defeito encontrado:**

| Defesa | Como foi verificada |
|---|---|
| Dono no `WHERE` (IDOR aninhado) | testes de posse; a mutação que remove a defesa derruba 6 testes |
| Consulta interna pelo objeto validado (IDOR lateral) | teste do vazamento; a mutação derruba 17 testes |
| Oficina privada: dono no `WHERE` ao criar orçamento e nas listas novas | testes de posse; as mutações estão em "Oficinas privadas e listagens" |
| Corrigir e apagar orçamento e item pendentes: item filtrado pelo orçamento validado, oficina com dono, só `PENDENTE`, trava da linha | 21 mutações medidas; as 21 derrubam testes (ver "Corrigir e apagar orçamento e item pendentes") |
| Manutenção sem orçamento: dono no `WHERE`, troca recente pelo veículo validado, chave composta no banco, trava do veículo | 21 mutações medidas (17 no código, 4 no banco); as 21 derrubam testes (ver "Manutenção sem orçamento") |
| App Expo: CORS por origem (lista fixa, vazia em produção) e sessão no aparelho (fila única, token fora do `localStorage`) | 27 mutações medidas; todas derrubam testes ou o lint (ver "App Expo: CORS por origem") |
| App Expo: telas de veículos e oficinas (guard em todas as telas com dados, id da URL validado, texto da API como texto) | 25 mutações medidas; as 25 derrubam testes (ver "App Expo: telas de veículos e oficinas") |
| Paginação: teto por página, deslocamento limitado, corte antes de somar os itens | 16 mutações medidas; as 16 derrubam testes (ver "Paginação das listagens") |
| Sessão: rotação com detecção de reuso, logout imediato, sessão com dono no `WHERE` | 24 mutações medidas; 22 derrubam testes (ver "Sessão: renovação com rotação e logout") |
| Exclusão da conta: senha, limite por conta antes do argon2, travas em ordem fixa, dono no `WHERE` de cada `DELETE` | 22 mutações medidas; as 22 derrubam testes (ver "Exclusão da conta") |
| Tabela `alertas` removida sem deixar código apontando para ela; migração com volta igual ao banco antigo | 6 mutações medidas; as 6 derrubam testes (ver "A tabela `alertas` saiu") |
| Comparação com a comunidade só agregada (mínimo de 5 usuários, mediana, um valor por usuário, dono fora) | 21 mutações medidas; 20 derrubam testes (ver "Comparação com a comunidade") |
| `PROXIES_CONFIAVEIS=3` | medido em produção com e sem `X-Forwarded-For` forjado |
| Consulta parametrizada | sqlmap no nível máximo: não injetável |
| Limite de tentativas sob tráfego real | o ZAP ativo foi bloqueado com ~330 respostas 429 |

**Nenhuma ferramenta nem teste encontrou injeção de SQL, XSS ou IDOR explorável na versão atual.** O que isso não garante está em "O que a varredura não prova" e em "Limites conhecidos".

O red team da aprovação (01/11/2026) não tem seção própria neste documento: os dois achados de entrada aparecem em "Entrada inválida", e a corrida está descrita no README ("Red team da aprovação").

## Controle de acesso (IDOR)

IDOR (*Insecure Direct Object Reference*) é quando a API recebe o id de um recurso e o entrega sem conferir se ele pertence a quem pediu. É a falha mais comum em APIs: trocar `/orcamentos/10` por `/orcamentos/11` e ler o orçamento de outra pessoa.

**Regras usadas em todas as rotas:**

- **O id do usuário vem do token** (JWT assinado pelo servidor), nunca da URL nem do corpo.
- **O dono fica dentro do `WHERE`** da mesma consulta que busca o dado, e não numa checagem separada depois.
- **"Não existe" e "é de outro" devolvem o mesmo 404, com o mesmo corpo.** Assim o atacante não descobre nem que o id existe.

### IDOR aninhado

**Cenário.** As rotas de orçamento ficam dentro do veículo: `/veiculos/{id_veiculo}/orcamentos/{id_orcamento}`. O orçamento não tem dono direto; o dono vem do veículo. A implementação ingênua confere só a primeira parte do caminho:

1. O veículo da URL é do usuário? **Sim**: o intruso põe o próprio veículo.
2. Busca o orçamento pelo id. **Devolve o orçamento alheio.**

Com `/veiculos/{veiculo_do_intruso}/orcamentos/{orcamento_da_vitima}`, o intruso lê, aprova e adiciona itens no orçamento de outra pessoa. Cada parte do caminho, isolada, parece válida; o defeito está na relação entre elas.

**Defesa.** `buscar_orcamento_do_usuario` (`api/main.py`) amarra as três condições numa consulta só:

```python
select(Orcamento)
.join(Veiculo)
.where(
    Orcamento.id == id_orcamento,
    Orcamento.id_veiculo == id_veiculo,
    Veiculo.id_usuario == id_usuario,
)
```

O `JOIN` confere o dono do veículo **ao qual o orçamento pertence de fato**, e não o veículo que veio na URL. Todas as rotas de orçamento passam por essa função: ler, adicionar item, aprovar/recusar, alertas e registrar a manutenção.

A segunda condição também fecha uma variação: o dono que põe no caminho **outro veículo dele mesmo**. Não é vazamento, mas deixaria a URL mentir sobre o veículo do orçamento, e as regras que dependem do veículo (o histórico de trocas, abaixo) leriam o veículo errado.

**Garantia.** Os testes `test_404_identicos` (em `test_orcamentos.py`, `test_aprovacao.py` e `test_alertas_api.py`) fazem quatro pedidos e exigem **quatro 404 com o mesmo texto**:

| Pedido | Quem pede |
|---|---|
| veículo da vítima + orçamento da vítima | intruso |
| **veículo do intruso + orçamento da vítima** (aninhado) | intruso |
| outro veículo do dono + orçamento do dono | dono |
| ids inexistentes | dono |

Nos testes de escrita (item, aprovação), o teste também confere no banco que nada mudou.

**Mutação conferida em 16/11/2026:** trocar a função pela versão ingênua (checa o veículo e depois busca o orçamento só pelo id) derruba **6 testes**. Nos testes de posse, o intruso passa a receber **200**.

### IDOR por caminho lateral

**Cenário.** A rota de alertas já confere o dono do orçamento (seção anterior). Só que, para gerar o alerta `TROCA_RECENTE`, ela faz uma **segunda consulta, interna**: "orçamentos aprovados anteriores com a mesma peça". Essa consulta não vem de nenhuma URL e por isso é fácil esquecer de filtrá-la.

Se ela buscar todos os orçamentos aprovados, a troca de óleo de **outro usuário** vira "troca anterior", e a mensagem do alerta conta ao dono a quilometragem e a época da manutenção de terceiros. Nenhum id foi adulterado e o atacante nem precisa agir: o dado vaza por um caminho que não é a porta da frente.

**O que foi feito.** Com o filtro retirado (mutação), o dono recebeu este alerta sobre uma troca feita no veículo de outra pessoa:

```json
{"tipo": "TROCA_RECENTE", "mensagem": "O item 'Óleo sintético (litro)' foi trocado há -68000 km e 0 meses."}
```

O km negativo é a diferença para o hodômetro de **outro veículo**: dado alheio dentro de uma resposta legítima.

**Defesa.** A consulta interna filtra pelo **veículo do orçamento já validado** (`orcamento.id_veiculo`, o objeto devolvido por `buscar_orcamento_do_usuario`), nunca pelo id que veio na URL. Isso virou regra do projeto: **toda consulta interna sobre dados do usuário filtra pelo objeto validado**.

**Garantia.** `test_troca_de_outro_usuario_nao_vaza` (`test_alertas_api.py`): o intruso aprova uma troca de óleo no próprio veículo, o dono abre um orçamento com óleo, e o teste exige **lista vazia** e nenhuma ocorrência de "trocado" na resposta. **Mutação conferida em 16/11/2026:** tirar o filtro do veículo derruba **17 testes** (suíte sem os testes lentos e sem o fuzzing).

### Histórico de manutenções

**Cenário.** A manutenção também não tem dono direto: o dono vem do orçamento, que vem do veículo. O atacante tentaria:

1. **Gravar no histórico alheio:** `POST /veiculos/{veiculo_do_intruso}/orcamentos/{orcamento_da_vitima}/manutencao`, o mesmo IDOR aninhado da seção anterior, agora numa rota de escrita.
2. **Ler o histórico alheio:** `GET /veiculos/{veiculo_da_vitima}/manutencoes`. O histórico diz quando e com que km o carro foi à oficina.
3. **Descobrir o estado do orçamento alheio:** se a rota respondesse 409 ("não aprovado") antes de conferir o dono, o intruso saberia que o orçamento existe e se já foi aprovado.
4. **Duplicar a manutenção** com pedidos simultâneos, ou mandar `status`, `id_orcamento` e `km_atual` no corpo.

**O que foi feito.** 88 testes novos: 70 em `test_manutencoes.py`, 4 no `test_seed.py`, 10 de regras puras e enums, e 4 do fuzzing, que passa a cobrir as duas rotas. Os testes de rota conferem o banco depois da resposta: 9 combinações de ids trocados (5 com o token do intruso, 4 com o do dono) recebem 9 × 404 com o mesmo texto, inclusive no orçamento da vítima ainda `PENDENTE`; o intruso que tenta depois do dono não altera a manutenção gravada; 5 pedidos simultâneos, em 10 rodadas, dão sempre 1 × 201 e 4 × 409, com uma linha só no banco.

**Defesa.**

- O `POST` usa `buscar_orcamento_do_usuario` (dono no `WHERE`) **antes** de qualquer regra de estado: a ordem é 404 → 409 → 422.
- O `GET` busca o veículo com o dono e filtra as manutenções por `veiculo.id`, o objeto já validado.
- Uma manutenção por orçamento em duas camadas: a trava da linha (`with_for_update`) com a checagem prévia, e a chave `UNIQUE` em `manutencoes.id_orcamento`, cujo `IntegrityError` vira 409, nunca 500.
- `forbid` no schema e `CHECK (km >= 0)` no banco (migração `5e1c7a9d2b40`).

**Garantia.** Mutações medidas em 04/12/2026 (arquivos `test_manutencoes.py` e `test_seed.py`):

| Mutação | Testes que caem |
|---|---|
| `POST` sem o dono (`session.get` no lugar de `buscar_orcamento_do_usuario`) | 3 |
| `POST` sem conferir `APROVADO` | 2 |
| `GET` sem o dono no `WHERE` do veículo | 4 |
| `GET` sem o filtro do veículo (lista manutenções de todos) | 4 |
| `GET` sem a ordem | 1 |
| Schema sem `forbid` / sem barrar data futura / sem o limite do km | 4 / 1 / 2 |
| Sem a regra da data / sem a regra do km | 1 / 1 |
| Sem a checagem prévia **e** sem tratar o `IntegrityError` | 3 (a rajada e o 409 dão 500) |
| Sem a trava **e** sem tratar o `IntegrityError` | 1 (a rajada) |
| Banco sem o `CHECK` (migração desfeita) | 1 (`test_banco_recusa_km_negativo`) |
| Só sem a checagem prévia, ou só sem a trava | **0** |

A última linha é esperada: cada uma dessas camadas, sozinha, é redundante com a chave `UNIQUE`, que continua barrando a segunda manutenção. Elas ficam porque devolvem o 409 sem depender de erro do banco; a garantia medida é a da `UNIQUE` com o tratamento do erro.

### Comparação com a comunidade

**Cenário.** `GET /veiculos/{id}/orcamentos/{id}/comparacao` é a primeira rota que lê, **de propósito**, dados de outros usuários: o preço que eles pagaram pelo mesmo item no mesmo carro. Aqui o risco não é só o id trocado na URL. O atacante tentaria:

1. **Ler o orçamento alheio** pela rota nova (o IDOR aninhado de sempre).
2. **Tirar da resposta o dado de uma pessoa:** com 1 usuário só na comunidade, a "média" é o preço exato que ele pagou; a descrição, a oficina ou o mínimo e o máximo também contariam algo de alguém.
3. **Se ver como comunidade:** se o próprio dono entrasse no cálculo, ele chegaria ao mínimo de usuários com os próprios orçamentos e a referência mostraria os valores de menos pessoas do que o mínimo.
4. **Envenenar a referência:** lançar um preço absurdo, ou muitos orçamentos numa conta só, para puxar a média.
5. **Puxar dados que não são do mesmo carro, aprovados ou recentes**, e com isso uma referência errada.

**O que foi feito.** 70 testes novos: 23 de regras puras (`test_comparacao.py`) e 47 da rota (`test_comparacao_api.py`). Cada teste da rota monta a comunidade de verdade no banco (usuários, veículos e orçamentos aprovados), com um modelo de carro único por teste, para não misturar com o seed nem com outros testes.

**Defesa.**

- O dono no `WHERE` (`buscar_orcamento_do_usuario`); orçamento alheio, inexistente ou com ids que não combinam dá o mesmo 404.
- A consulta interna parte do **veículo já validado**: fica de fora o dono desse veículo, e marca, modelo e combustível vêm desse objeto.
- A resposta é uma lista branca (`response_model`): mediana, quantidade de usuários e diferença; nenhum valor individual, mínimo, máximo, oficina ou descrição de terceiros.
- Mínimo de **5 usuários diferentes**; **mediana**, não média; **um valor por usuário** (a mediana dos valores dele).
- Só orçamentos `APROVADO`, dos últimos 24 meses (`inicio_janela`), com valor maior que zero; categorias genéricas ("Mão de obra", "Material de consumo/diversos") sem referência. As categorias de serviço ("Serviço: freios" e outras, ids 31 a 40) separam a mão de obra por sistema do carro e têm referência como qualquer categoria.
- Só contam usuários cadastrados há **mais de 30 dias** (`DIAS_CONTA_COMUNIDADE`), contados na hora da consulta pelo relógio do banco: contas criadas para forjar a referência precisam esperar.
- A faixa de mercado vem só da fonte `MANUAL`: uma faixa futura calculada dos preços dos usuários (`HISTORICO`) não entra no campo `mercado`.

**Garantia.** Mutações medidas em 05/12/2026 (arquivos `test_comparacao.py` e `test_comparacao_api.py`, 70 testes):

| Mutação | Testes que caem |
|---|---|
| Sem o dono no `WHERE` (`session.get` no lugar de `buscar_orcamento_do_usuario`) | 3 |
| Consulta interna sem tirar o próprio dono | 1 |
| Sem o filtro `APROVADO` | 2 |
| Sem a janela de 24 meses / janela com `>` no lugar de `>=` | 1 / 1 |
| Sem o filtro de combustível / de marca / de modelo | 1 / 1 / 1 |
| Sem normalizar / sem tirar acento / sem juntar espaços / sem minúsculas / minúsculas sem a collation ICU | 1 / 1 / 1 / 1 / 1 |
| Sem tirar o valor zero | 1 |
| Mínimo de 4 usuários em vez de 5 | 12 |
| Contar linhas em vez de usuários | 3 |
| Média em vez de mediana | 4 |
| Categoria genérica com referência na resposta | 1 |
| "Material de consumo/diversos" fora da lista de genéricas | 1 |
| Faixa de mercado sem o filtro da fonte `MANUAL` | 1 |
| Categoria genérica só na consulta | **0** |

A última linha é esperada: tirar a categoria genérica da consulta só poupa trabalho ao banco; quem garante que ela fica sem referência é a regra da resposta, que derruba 1 teste.

**Categorias de serviço (06/12/2026).** A migração `8328f58c2cce` insere as categorias com ids fixos (31 a 40). Se a sequência do id não for acertada depois, a próxima categoria criada recebe um id que já existe e o cadastro quebra. Mutações medidas:

| Mutação | Resultado |
|---|---|
| Categoria de serviço (33) posta na lista de genéricas | 2 testes caem (`test_categorias.py`, `test_comparacao_api.py`) |
| Nome de uma categoria diferente no `seed.sql` e na migração | 1 teste cai (`test_categorias.py`) |
| Grupo `MOTOR` ou intervalo de 10.000 km numa categoria de serviço do `seed.sql` | 1 teste cai em cada (`test_categorias.py`) |
| Migração sem acertar a sequência (`setval`) | numa cópia do banco, depois de descer e subir, a próxima categoria colide com um id fixo (`UniqueViolation`) |

As contas falsas descritas abaixo valem igual para as categorias de serviço: é o mesmo cálculo.

**Idade da conta (06/12/2026).** Cenário: o cadastro é aberto, e 5 contas criadas na hora bastavam para forjar a referência de um carro. Agora a consulta da comunidade só conta usuários com conta de mais de 30 dias. Os testes envelhecem as contas no banco (`criado_em`); os que provam que alguém não conta por outro motivo (o próprio dono, orçamento pendente, fora da janela, outro carro, valor zero, um valor por usuário) usam conta antiga, para não passarem só por causa da idade. Mutações medidas:

| Mutação | Testes que caem |
|---|---|
| Sem o filtro de idade | 3 |
| 29 dias no lugar de 30 / 31 no lugar de 30 | 1 / 1 |
| `<=` no lugar de `<` | **0** |
| Regressão, conferida de novo: sem o dono no `WHERE` / sem tirar o próprio dono / sem o filtro `APROVADO` / janela com `>` / sem combustível / sem marca / sem modelo / sem tirar o valor zero / contar linhas em vez de usuários | 3 / 1 / 2 / 1 / 1 / 1 / 1 / 1 / 2 |

O `<=` é esperado: o teste não consegue criar uma conta com exatamente 30 dias no instante da consulta; a borda é coberta por 30 dias menos 1 minuto (não conta) e mais 1 minuto (conta). "Contar linhas" derruba 2 testes também no `main`; o 3 da tabela de 05/12 veio de outra forma de aplicar a mutação.

**O que a defesa não cobre.** Contas falsas com mais de 30 dias: a idade da conta atrasa o ataque, não o impede. Com 4 contas e valores escolhidos (2 muito baixos e 2 muito altos), a mediana dos 5 passa a ser exatamente o valor do 5º usuário. O atacante descobre um preço pago nos últimos 24 meses, sem saber por quem, em que oficina ou quando. Com 5 contas, ele define sozinho a referência de um carro que ainda não tem usuários reais. Mesmo sem contas falsas, quem acompanha a resposta ao longo do tempo vê a mediana mudar quando `usuarios` passa de 5 para 6, o que dá uma ideia aproximada do valor de quem entrou. Os casos estão em "Limites conhecidos".

### Oficinas privadas e listagens

**Cenário.** A oficina deixou de ser catálogo compartilhado e passou a ter dono (migração `8cc678661fb5`). Junto vieram quatro rotas de leitura: `GET /oficinas`, `GET /veiculos`, `GET /veiculos/{id}/orcamentos` e `GET /usuarios/me`. O atacante tentaria:

1. **Usar a oficina de outra pessoa** no próprio orçamento (`"id_oficina": <id da oficina alheia>`). O orçamento ficaria ligado a um dado alheio, e a diferença entre "oficina alheia" e "não existe" contaria quais ids existem.
2. **Escolher o dono** ao cadastrar a oficina, mandando `id_usuario` no corpo.
3. **Listar o que é dos outros:** as oficinas, os veículos ou os orçamentos de todos, se a lista esquecer o filtro do dono.
4. **Usar as oficinas antigas, sem dono** (as 5 fictícias que já estavam em produção), que não são de ninguém.
5. **Ler a lista de orçamentos do veículo alheio**, ou descobrir se um veículo existe pela diferença entre "lista vazia" e "não encontrado".

**O que foi feito.** 95 testes novos (de 645 para 740) conferem o banco depois da resposta: a oficina do intruso, uma oficina sem dono criada pelo teste e um id inexistente devolvem o **mesmo** 422 com o mesmo texto, e nenhum orçamento é gravado; `id_usuario`, `id` e `criado_em` no corpo dão 422 e nenhuma oficina é criada; cada lista traz só os dados do dono; a lista de orçamentos de veículo alheio e a de veículo inexistente dão o mesmo 404; 11 tokens forjados dão 401 em todas as rotas novas. No seed, um teste confere que nenhum orçamento aponta para oficina de outro dono.

**Defesa.**

- A oficina do orçamento é buscada com o id **e o dono no mesmo `WHERE`**; o id gravado é o da oficina devolvida pela consulta, não o do corpo. Oficina alheia, sem dono e inexistente caem no mesmo 422 "Oficina inválida.".
- A ordem continua 404 → 422: o veículo é conferido antes da oficina, então o intruso não chega a testar oficinas em veículo alheio.
- `POST /oficinas` grava o dono a partir do token; `forbid` barra `id_usuario` no corpo, e a resposta não devolve `id_usuario`.
- Cada lista filtra pelo dono do token; a de orçamentos busca antes o veículo com o dono (404 igual ao de inexistente) e filtra pelo `veiculo.id` validado.
- Sem dono = fora: `id_usuario` vazio nunca casa com o usuário do token, então as oficinas antigas não aparecem nem servem para orçamento novo, sem precisar apagá-las.

**Garantia.** Mutações medidas em 16/12/2026, rodando `test_oficinas.py`, `test_orcamentos.py`, `test_veiculos.py`, `test_seed.py`, `test_auth.py`, `test_status.py`, `test_catalogo.py` e `test_migracoes.py` (sem os testes lentos):

| Mutação | Testes que caem |
|---|---|
| `POST` de orçamento: oficina buscada sem o dono no `WHERE` | 2 |
| `GET /oficinas` sem o filtro do dono | 5 |
| `POST /oficinas` sem gravar o dono | 15 falhas e 60 erros (a `fabrica` deixa de conseguir criar orçamentos) |
| `GET /veiculos` sem o filtro do dono | 2 |
| Lista de orçamentos: veículo buscado sem o dono (`session.get`) | 1 |
| Lista de orçamentos sem o filtro do veículo validado (lista os de todos) | 5 |
| Lista de orçamentos com uma consulta por orçamento (N+1) | 1 (`test_consultas_nao_crescem_com_os_orcamentos`) |
| Lista de orçamentos sem a ordem | 1 |
| `GET /usuarios/me` sem conferir usuário apagado | 1 |
| OpenAPI sem o 409 do `DELETE` de veículo / sem o 401 do `GET /oficinas` | 1 / 1 |
| `OficinaCriar` sem `forbid` / sem aparar espaços / sem o padrão do telefone | 3 / 2 / 2 |
| `GET /oficinas` sem a collation `und-x-icu` | **0** |

A última linha é esperada no banco local: a ordenação padrão dele já põe `Ábaco` antes de `auto` e de `Oficina`, então tirar a collation não muda o resultado. A collation explícita fica para o resultado não depender da configuração do banco (com a ordenação `C`, `Oficina` viria antes de `auto` e `Ábaco` por último), como em `GET /categorias`.

**Lixo no banco durante as mutações.** Na primeira rodada, dois testes deixaram linhas quando a defesa estava quebrada: o 201 inesperado gravou um orçamento que ninguém apagava e contaminou as mutações seguintes. Os testes passaram a apagar o que foi criado antes do `assert`, e a `fabrica` passou a registrar toda oficina que cria. Os números acima vêm da segunda rodada, num banco recriado, com a contagem de linhas conferida depois de cada mutação.

### Paginação das listagens

**Cenário.** As quatro listas (`GET /veiculos`, `GET /oficinas`, a de orçamentos e a de manutenções de um veículo) devolviam tudo de uma vez. Uma conta com milhares de registros deixaria cada leitura cara para o banco e para o celular. O atacante tentaria:

1. **Pedir uma página gigante** (`limite=1000000`) ou um número que estoura o `INTEGER` (`limite=10**30`), para forçar uma leitura enorme ou um 500.
2. **Pedir um deslocamento enorme**, que obriga o banco a percorrer e descartar milhões de linhas.
3. **Mandar lixo** no parâmetro: texto, `1.5`, `Infinity`, byte nulo, zero, negativo.
4. **Ver dados de outra pessoa** em alguma página, se o corte da página escapar do filtro do dono.

**O que foi feito.** `test_paginacao.py` (90 testes) roda as mesmas checagens nas quatro listas: as páginas juntas são iguais à lista completa, sem repetir nem pular; o fim da lista dá lista vazia; o padrão é 50; `limite=1` e o teto (100 itens, deslocamento de 10 000) são aceitos; nenhuma página traz id de outro usuário; na lista de orçamentos, o total de cada um é igual ao do detalhe; oficinas com o mesmo nome saem na ordem do `id`. Dezesseis valores inválidos dão 422, sem ecoar o valor, em cada lista; com o parâmetro repetido, vale o último (`?limite=500&limite=1` devolve 1 item; `?limite=1&limite=500` dá 422).

**Defesa.**

- `limite` (1 a 100, padrão 50) e `deslocamento` (0 a 10 000) são validados antes da consulta da lista (a sessão do token é conferida antes); fora da faixa é 422. Parâmetro repetido vale pelo último, também validado, então não há como passar do teto.
- O corte (`LIMIT`/`OFFSET`) entra na mesma consulta que já filtra pelo dono; nas rotas aninhadas, depois de o veículo ser buscado com o dono (404 igual ao de inexistente).
- Toda ordem tem desempate pelo `id`, para a página seguinte começar exatamente onde a anterior parou.
- Na lista de orçamentos, a página é cortada numa subconsulta só de orçamentos, **antes** de juntar os itens; cortar depois cortaria linhas de item, e um orçamento com muitos itens encheria a página sozinho, com total errado.

**Garantia.** Mutações medidas em 17/12/2026, rodando `test_paginacao.py`, `test_veiculos.py`, `test_oficinas.py`, `test_orcamentos.py` e `test_manutencoes.py`:

| Mutação | Testes que caem |
|---|---|
| `GET /veiculos` sem `limite` / sem `deslocamento` | 4 / 4 |
| `GET /oficinas` sem `limite` / sem `deslocamento` | 4 / 4 |
| `GET /oficinas` sem o desempate pelo `id` | 1 |
| Orçamentos cortados depois de juntar os itens | 3 |
| Orçamentos: página cortada sem a ordem por data | 1 |
| Orçamentos sem `limite` / sem `deslocamento` | 4 / 3 |
| Manutenções sem `limite` / sem `deslocamento` | 2 / 3 |
| `limite` sem teto / aceitando zero | 12 / 4 |
| `deslocamento` sem teto / aceitando negativo | 4 / 4 |
| Padrão de 100 em vez de 50 | 2 |

Na primeira rodada, duas mutações passaram: o desempate (nenhum teste tinha nomes repetidos) e o padrão (o teste lia o valor do próprio `config.py` e mudava junto com ele). Os testes passaram a fixar os números documentados (50, 100 e 10 000) e ganharam o caso de oficinas com o mesmo nome; as duas foram medidas de novo e caem. A revisão independente pediu a mutação "orçamentos sem `limite`", medida depois com os testes finais.

### Corrigir e apagar orçamento e item pendentes

**Cenário.** Até a Fase 5, orçamento e item só podiam ser criados; um erro de digitação ficava para sempre. Quatro rotas novas (`PATCH` e `DELETE` do orçamento e do item) abrem quatro formas de escrever num dado que pode ser de outra pessoa. O atacante tentaria:

1. **Mexer no orçamento alheio** trocando os ids da URL (o IDOR aninhado de sempre), agora em rotas de escrita.
2. **Mexer num item alheio pela URL de um orçamento próprio:** `PATCH /veiculos/{meu}/orcamentos/{meu}/itens/{item_da_vitima}`. Se a consulta do item filtrar só pelo id, a posse do orçamento não protege o item.
3. **Ligar o orçamento à oficina de outra pessoa** pelo `id_oficina` do corpo, para descobrir quais ids de oficina existem ou misturar os dados dela com os seus (a regra que a Fase 3 fechou no `POST`).
4. **Reescrever o passado:** mudar valor, km ou data de um orçamento já aprovado, que alimenta o histórico, a troca recente e a comparação com a comunidade.
5. **Corrida com a aprovação:** corrigir ou apagar no mesmo instante em que o orçamento é aprovado, para aprovar um valor e gravar outro, ou cadastrar um item no meio da exclusão e deixar um item solto.
6. **Corpo adulterado:** `null` nos campos, corpo vazio, `status: PENDENTE` (reabrir), campos que não existem (`id`, `id_veiculo`, `total`).

**O que foi feito.** As quatro rotas, sem migração (decisões D1, D3 e D6 da Fase 5). `test_orcamento_edicao.py` confere o banco depois de cada resposta (orçamento, itens e o vizinho do mesmo veículo), com dono × intruso, e roda as corridas com uma transação que segura a trava enquanto a requisição chega.

**Defesa.**

- **Dono no `WHERE` do orçamento** (`buscar_orcamento_do_usuario`), o mesmo das outras rotas aninhadas: orçamento alheio, veículo alheio ou ids que não combinam dão o mesmo 404.
- **Item filtrado pelo orçamento já validado:** `buscar_item_do_orcamento` procura o id do item **e** `id_orcamento` igual ao do orçamento que passou pela posse, nunca pelo id da URL. O item de outro orçamento (alheio ou do próprio dono) dá 404 `Item não encontrado.`, igual a um item inexistente.
- **Oficina com o dono no `WHERE`:** a oficina nova precisa ser do usuário do token; a de outro usuário, a sem dono e a inexistente dão a mesma resposta (422 `Oficina inválida.`).
- **Ordem das respostas:** 404 do orçamento (posse) → 404 do item → 409 (estado) → 422 (oficina, categoria). Com corpo válido, o intruso não descobre se o orçamento já foi decidido nem se a oficina dele seria aceita; corpo inválido dá 422 antes de qualquer consulta, igual para todo alvo.
- **Só `PENDENTE` muda:** `transicao_valida` exige `PENDENTE` também na correção sem status; orçamento decidido dá 409 nas quatro rotas, e nada muda.
- **Trava da linha do orçamento** (`FOR UPDATE`) nas quatro rotas, a mesma da aprovação e do `POST` de item. Quem chega no meio da aprovação espera e recebe 409; o item que chega no meio da exclusão espera e recebe 404. Nenhuma rota nova trava o veículo, então a ordem das travas continua a da exclusão de conta (veículo → orçamento).
- **Tudo ou nada:** correção e decisão no mesmo `commit`; aprovar sem item dá 409 e desfaz a correção. Apagar o orçamento apaga os itens antes, na mesma transação.
- **Schemas com `extra="forbid"`, pelo menos um campo e `null` recusado** (o campo tem tipo não opcional com padrão `None`, como no `PATCH` de veículo); `status` só aceita `APROVADO` ou `RECUSADO`.
- **Recusa do banco não vira 500:** restrição violada no `commit` dá `rollback`, log sem dados do usuário (`avisar_erro_banco`) e 409 ou 422.

**Garantia.** Mutações medidas em 17/12/2026, uma por vez, rodando `test_orcamento_edicao.py` e `test_aprovacao.py` (194 testes; 195 nas duas remedidas depois da revisão): 21 mutações, as 21 derrubam testes.

| Mutação | Testes que caem |
|---|---|
| Sem a trava do orçamento: `PATCH` / `DELETE` do orçamento | 2 / 2 (os testes de corrida) |
| Sem a trava do orçamento: `PATCH` / `DELETE` do item | 1 / 1 |
| `PATCH` do orçamento sem checar o status | 13 |
| Sem checar `PENDENTE`: `DELETE` do orçamento / `PATCH` do item / `DELETE` do item | 4 / 3 / 3 |
| Oficina sem o dono no `WHERE` | 1 |
| Item sem o orçamento no `WHERE` | 4 |
| Corrigir e aprovar sem exigir item | 4 |
| Sem `exclude_unset`: orçamento / item (campos não enviados viram `None`) | 34 / 2 |
| Item sem checar a categoria | 1 |
| Apagar o orçamento sem apagar os itens antes | 5 |
| Erro do banco sem tratamento: `DELETE` do orçamento / `PATCH` do item | 1 / 1 |
| Corpo vazio aceito: orçamento / item | 2 / 1 |
| Sem `extra="forbid"`: orçamento / item | 8 / 3 |

Na primeira rodada, três mutações (as dos erros do banco e a do `DELETE` sem apagar os itens) deixaram lixo no banco de teste: a exceção escapava da rota antes de o teste desfazer a troca do `commit`, e a limpeza da `fabrica` rodava com o `commit` ainda trocado. O teste passou a usar `monkeypatch.context()`, que desfaz a troca mesmo com exceção; o lixo (6 usuários de teste e os dados deles) foi apagado, e as três foram medidas de novo, sem sobra.

**Revisão independente.** Uma revisão com contexto limpo (técnica e funcional), sem Crítico nem Alto. O único achado (Baixo): num orçamento sem itens, `{"id_oficina": <de outro usuário>, "status": "APROVADO"}` dava 422 em vez de 409, fora da ordem do projeto, e os campos eram aplicados antes da consulta do item, fora do `try` do `commit`. A checagem do item passou para antes de aplicar qualquer campo, com teste novo para esse caso; a mutação "corrigir e aprovar sem exigir item" e a da oficina sem o dono foram medidas de novo (4 e 1).

### Manutenção sem orçamento

**Cenário.** A Fase 5 deixa o dono lançar uma manutenção sem orçamento (data, km, tipo, descrição e categorias trocadas) e apagar manutenções dos dois tipos. A manutenção sem orçamento entra no alerta `TROCA_RECENTE`, que até então só lia orçamentos aprovados. O atacante tentaria:

1. **Lançar no veículo de outra pessoa** pelo id da URL, para sujar o histórico dela e os alertas dela.
2. **Apagar a manutenção alheia** trocando os ids da URL, inclusive com o id da manutenção de outra pessoa na URL do próprio veículo.
3. **Ler o histórico alheio pelo alerta:** se a consulta nova da troca recente não filtrar pelo veículo, a manutenção de outra pessoa aparece como "trocado há X km" no orçamento do atacante.
4. **Ligar uma manutenção ao orçamento de outro veículo**, para que o histórico de um carro conte no outro.
5. **Corpo adulterado:** `valor`, `id_oficina`, `id_orcamento` ou `status` no corpo, categoria inexistente ou repetida, lista gigante, data futura, `Infinity`, byte nulo.
6. **Corrida com a exclusão:** lançar no mesmo instante em que o veículo ou a conta é apagada, para deixar uma manutenção órfã ou derrubar a exclusão.

**O que foi feito.** Migração `c41f8a2d6e09` e as rotas `POST /veiculos/{id}/manutencoes` e `DELETE /veiculos/{id}/manutencoes/{id_manutencao}`. A migração foi ensaiada numa cópia do banco de teste: as 7 manutenções existentes receberam o veículo do orçamento delas, a volta **recusou** descer enquanto havia uma manutenção sem orçamento (sem apagar nada) e, sem ela, voltou a um esquema idêntico ao de antes; o esquema migrado é idêntico ao de um banco novo criado pelo `schema.sql`. `test_manutencao_avulsa.py` confere o banco depois de cada resposta, com dono × intruso.

**Defesa.**

- **Dono no `WHERE`:** o `POST` busca o veículo com o dono (404 igual ao de inexistente); o `DELETE` busca a manutenção pelo id, pelo veículo da URL e pelo dono do veículo numa consulta só (404 `Manutenção não encontrada.` igual para alheia, de outro veículo, inexistente ou já apagada) e apaga pelo id já validado.
- **Troca recente filtrada pelo veículo do orçamento já validado** (`orcamento.id_veiculo`) e pela data (só o que veio antes do orçamento).
- **Chave estrangeira composta** (`id_orcamento`, `id_veiculo`) → `orcamentos (id, id_veiculo)`: o banco recusa a manutenção ligada ao orçamento de outro veículo, mesmo gravada por fora da API. O `CHECK` da descrição e a chave do veículo completam o banco.
- **Schema com `extra="forbid"`**, de 1 a 20 categorias sem repetição, ids dentro do `INTEGER`, descrição com o tipo `Texto`; categoria inexistente dá 422 antes de tocar no banco.
- **Trava do veículo ao lançar** (`FOR KEY SHARE`): o lançamento no meio da exclusão espera e recebe 404. A exclusão de conta apaga as manutenções pelo veículo (as duas espécies), e as categorias saem pela cascata.
- **Erro do banco não vira 500:** `rollback`, log sem dados do usuário e 422.
- **Ordem das travas no registro da manutenção de orçamento:** a chave nova `manutencoes.id_veiculo` faz o `INSERT` pedir a trava do veículo. A revisão independente apontou que `POST .../orcamentos/{id}/manutencao` travava o orçamento e só depois, no `INSERT`, o veículo, na ordem inversa da exclusão de conta (veículos → orçamentos): as duas se travavam mutuamente (deadlock) e uma recebia 500. O teste `test_registro_trava_o_veiculo_antes_do_orcamento` reproduziu o deadlock (`OperationalError`) antes da correção. Agora a rota trava primeiro o veículo com o dono (`FOR KEY SHARE`) e só depois o orçamento, pelo veículo já validado; quem chega no meio da exclusão espera e recebe 404.

**Garantia.** Mutações medidas em 18/12/2026, uma por vez, rodando `test_manutencao_avulsa.py`, `test_manutencoes.py`, `test_exclusao_conta.py` e `test_alertas_api.py` (269 testes; 270 na mutação da ordem das travas, medida depois da revisão): 21 mutações (17 no código e 4 no banco), as 21 derrubam testes.

| Mutação | Testes que caem |
|---|---|
| `POST`: veículo sem o dono no `WHERE` / sem a trava do veículo | 1 / 1 (a corrida recebe 422 em vez de 404) |
| `POST`: sem conferir as categorias antes de gravar | 2 (o banco recusa, mas o erro passa a chegar ao banco e ao log) |
| `POST`: erro do banco sem tratamento | 1 |
| Registro da manutenção de orçamento sem travar o veículo antes do orçamento | 1 (deadlock com a exclusão, `OperationalError`) |
| `DELETE`: sem o dono no `WHERE` / sem o veículo da URL no `WHERE` | 1 / 1 |
| Troca recente: sem as manutenções sem orçamento / sem o filtro do veículo / sem o filtro da data | 3 / 2 / 1 |
| Exclusão de conta apagando manutenções só pelo orçamento | 3 |
| Lista só com manutenções de orçamento | 1 |
| Schema: categoria repetida / mais de 20 / lista vazia / sem `extra="forbid"` / data futura | 1 / 1 / 1 / 5 / 1 |
| Banco sem a chave composta (orçamento de outro veículo) / sem o `CHECK` da descrição | 1 / 2 |
| Banco sem a chave do veículo | 3 (o `DELETE /veiculos` passa e deixa a manutenção órfã) |
| Banco sem a cascata das categorias | 9 (apagar manutenção com categorias vira erro) |

As duas últimas mutações de banco deixaram lixo no banco de teste, que é o estrago que essas restrições impedem: uma manutenção órfã (o veículo foi apagado sem a chave) e, sem a cascata, dados que a limpeza da `fabrica` não conseguiu apagar. O banco de teste foi limpo (só usuários `pytest_…@teste.com` e os dados deles) e voltou às contagens do seed; a mutação da chave do veículo foi medida de novo, com a órfã apagada antes de recriar a chave.

### O que não é IDOR

Categorias e faixas de preço de referência são **catálogo compartilhado**: não têm dono, e a consulta não filtra por usuário, de propósito. O risco ali é outro. Quando as faixas vierem dos preços lançados pelos usuários, alguém pode lançar valores falsos para mexer na referência (**envenenamento de dados**). Por isso, os alertas só usam as faixas de fonte `MANUAL`, pesquisadas e gravadas pelo projeto. A comparação com a comunidade usa os preços dos usuários, mas só na própria rota e com as defesas da seção anterior.

## Entrada inválida (fuzzing e byte nulo)

Esta seção trata de **entrada que ninguém previu**. Não é o ataque esperto, é o valor estranho: um caractere invisível, um número fora do comum, um tipo errado. Se a API devolve **500 (erro interno)** em vez de **422 (entrada recusada)**, isso já é um achado. Significa que o dado passou da validação e quebrou algo lá dentro. Nesse caso, o atacante tem um jeito barato de derrubar pedidos e muitas vezes recebe pistas do que existe por trás.

### Fuzzing com Schemathesis

**O que é.** Fuzzing é bombardear a API com entradas geradas automaticamente e observar o que quebra. O Schemathesis lê o contrato da API (`/openapi.json`, que o FastAPI gera a partir dos schemas) e monta pedidos para todas as rotas: válidos, quase válidos e absurdos. A ferramenta não sabe o que a rota deveria fazer; ela só confere duas coisas:

- **nenhuma resposta 500;**
- **toda resposta dentro do contrato**, ou seja, a API devolve o formato que ela mesma promete.

**Como roda** (`tests/test_fuzz.py`, dentro do pytest e no CI a cada push): com o token de um usuário criado para o teste, em duas rodadas por rota.

| Rodada | Ids no caminho | O que exercita |
|---|---|---|
| `test_fuzz_ids_quaisquer` | sorteados | quase sempre 404: o caminho de quem tenta o recurso alheio |
| `test_fuzz_recursos_do_dono` | os do próprio usuário | os corpos de verdade: criar, alterar, aprovar |

Tudo o que o fuzzing cria é apagado no fim do módulo.

**Achados (08/11/2026):**

| Achado | Antes | Depois |
|---|---|---|
| Byte nulo em campo de texto (detalhes abaixo) | **500** | 422 |
| Regras checadas dentro da rota (ano, oficina inválida etc.) devolviam o erro como texto, mas o contrato promete uma lista | resposta fora do contrato | o mesmo formato de lista da validação automática (`erro_422` em `api/erros.py`) |

O segundo achado não é uma falha explorável, mas pesa: um cliente que confia no contrato quebra ao receber um formato diferente.

### O byte nulo

**Cenário.** O caractere `\x00` (byte nulo) é texto válido para o Python e para o JSON, mas o **PostgreSQL não aceita esse caractere em campo de texto**. Um cadastro com `"marca": "A\u0000B"` passava por toda a validação (tamanho certo, tipo certo) e só explodia no banco:

```text
psycopg.DataError: PostgreSQL text fields cannot contain NUL (0x00) bytes
```

Resultado: **500** em toda rota que grava ou busca texto (`nome`, `marca`, `modelo`, `motor`, `placa`, `descricao` e a busca por placa).

**Defesa.** Um tipo próprio, `Texto` (`api/schemas.py`), que é `str` com uma validação a mais: recusa o byte nulo **antes** de qualquer consulta. Todo campo de texto de entrada usa esse tipo, e isso virou regra do projeto para as rotas novas. A checagem em si é uma função pura em `api/regras.py`:

```python
def texto_sem_nulo(texto):
    return "\x00" not in texto
```

**Garantia.** O fuzzing achou o byte nulo, mas **não serve para garantir que ele continue barrado**, e isso foi medido. Com a defesa desligada (mutação, 16/11/2026), o fuzzing rodou 5 vezes e **só pegou o defeito em 1**. A explicação é que o Schemathesis sorteia as entradas, e o byte nulo é só uma das possibilidades. Por isso, depois do achado, cada campo ganhou um **teste fixo** com `"A\x00B"`: 11 testes em `test_fuzz.py`, que cobrem o cadastro e a alteração de veículo, a busca por placa, o item do orçamento e o cadastro de usuário. Nos testes de escrita, o teste também confere no banco que nada foi gravado. Com a mesma mutação, **os 11 caem**.

> **Lição de método:** o fuzzing é bom para **descobrir**; o teste fixo é o que **trava** o defeito descoberto. Cada achado de fuzzing vira um teste determinístico.

### A mesma classe de erro: `Infinity` e o limite do `INTEGER`

Dois achados do red team da rota de aprovação (01/11/2026) seguem o mesmo padrão "entrada estranha → 500":

| Entrada | Por que dava 500 | Defesa | Garantia |
|---|---|---|---|
| `{"status": Infinity}` (e `NaN`, `-Infinity`) cru no JSON | o 422 da validação ecoava o valor recebido, e `Infinity` não pode ser escrito em JSON válido: a resposta de erro quebrava ao ser montada | o tratador de erro de validação (`validacao_sem_input`, `api/erros.py`) tira o valor recebido da resposta; o erro diz o campo e o motivo, não repete a entrada | `test_json_com_infinity_cru_422`; com o tratador desligado, os 3 casos caem (conferido em 16/11/2026) |
| id no caminho acima de 2.147.483.647 | a coluna é `INTEGER`; o valor passava na validação e estourava no banco | o tipo `IdCaminho` exige um id entre 1 e 2.147.483.647 | testes de ids adulterados (`0`, `-1`, `1e3`, `2**31`, 30 dígitos…) nas rotas de aprovação e alertas |

O último caso fecha o ciclo do fuzzing: em 08/11/2026, com o limite do `IdCaminho` retirado de propósito, **o fuzzing derrubou 7 rotas com 500 sem ajuda**. Foi o mesmo achado do red team, agora encontrado pela ferramenta (registrado no README; não refeito em 16/11).

**O que o fuzzing não cobre:** ele não entende regra de negócio. Um IDOR devolve um 200 bem formado, dentro do contrato, e por isso **passa no fuzzing**. Quem cobre esses casos são os testes de posse da seção anterior.

## Limite de tentativas (rajada e semáforo do argon2)

**Cenário.** Sem limite, o login é uma porta que aceita palpites infinitos. Três ataques usam isso:

- **Força bruta:** muitas senhas contra um e-mail.
- **Password spraying:** uma senha comum (`123456`) contra muitos e-mails. Fica abaixo de qualquer limite por e-mail.
- **Esgotar o servidor:** cada login confere a senha com **argon2**, um hash feito de propósito para ser caro (cerca de 64 MiB de memória por conferência). Uma rajada de logins errados derruba o servidor sem acertar senha nenhuma. Em produção o contêiner tem **512 MB**.

**Defesa: os limites.**

| Rota | Limite | Por quê |
|---|---|---|
| Login, por e-mail | 5 falhas em 15 min | força bruta numa conta |
| Login, por IP | 20 falhas em 15 min | *password spraying* (muitos e-mails, um IP) |
| Cadastro, por IP | 5 tentativas por hora | criação de contas em massa |

As decisões que importam para a segurança:

- **O 429 vem antes do argon2.** O pedido bloqueado não gasta hash, e nem a senha certa passa durante o bloqueio; se passasse, o atacante saberia que acertou.
- **E-mail que não existe bloqueia igual.** Se o limite só contasse contas reais, o 429 revelaria quais e-mails estão cadastrados.
- **O sucesso zera o e-mail, mas não o IP.** Se zerasse o IP, quem tem uma conta válida intercalaria o próprio login entre os palpites em contas alheias e nunca seria bloqueado.

### A rajada: o limite que não limitava (TOCTOU)

**Cenário.** A primeira versão fazia o óbvio, em três passos:

1. **checa:** este e-mail já tem 5 falhas?
2. confere a senha (argon2, centenas de milissegundos);
3. **registra** a falha.

Com pedidos um de cada vez, funciona. Com **30 pedidos ao mesmo tempo**, todos passam pelo passo 1 antes que qualquer um chegue ao passo 3, e todos veem "0 falhas". É uma corrida do tipo **TOCTOU** (*time of check to time of use*): entre checar e agir, o estado muda.

**O que foi medido.** A versão antiga foi reconstruída em 16/11/2026 (mutação) e recebeu 30 logins errados simultâneos com argon2 real, na nuvem do Claude:

| Versão | 401 | 429 | Pico de memória do processo |
|---|---|---|---|
| Checa → confere → registra, sem semáforo (a original) | **30** | **0** | **2.014 MB** |
| Checa e registra juntos, sem semáforo | 5 | 25 | 411 MB |
| Checa e registra juntos, com semáforo (a atual) | 5 | 25 | **219 MB** |

O processo parte de cerca de 150 MB. A primeira linha mostra **dois defeitos somados**: o limite não barrou nada (30 senhas testadas contra um limite de 5) e o pico passou de 2 GB, **quatro vezes a memória do contêiner de produção**. Os números batem com a medição original de 12/11/2026.

**Defesa 1: checar e registrar no mesmo passo.** `tentar` (`api/limite.py`) faz as duas coisas **dentro da mesma trava** (`threading.Lock`): ou a tentativa é registrada na entrada, ou o pedido recebe 429. Não existe mais intervalo entre checar e registrar. Em caso de sucesso, a tentativa do IP é **devolvida** e as falhas do e-mail são zeradas.

```text
pedido → tentar (checa e registra na mesma trava) → bloqueado: 429, sem conferir a senha
                                                  → liberado: confere a senha
```

**Defesa 2: no máximo 2 hashes ao mesmo tempo.** Mesmo com o limite certo, pedidos legítimos simultâneos ainda somam memória. O semáforo `vagas_hash` (`BoundedSemaphore(2)`) envolve todo uso do argon2 (`gerar_hash` e `verificar_senha` em `api/seguranca.py`): o terceiro pedido espera na fila em vez de alocar mais 64 MiB. A tabela mostra o efeito de cada defesa isolada: o limite sozinho leva o pico a 411 MB; o semáforo leva a 219 MB.

**Garantia.**

| Teste (`tests/test_limite.py`) | O que exige | Com a defesa removida (16/11/2026) |
|---|---|---|
| `test_rajada_de_logins_respeita_o_limite` | 30 logins simultâneos, 3 vezes: exatamente 5 × 401 e 25 × 429 | falha (versão antiga: 30 × 401) |
| `test_no_maximo_dois_hashes_ao_mesmo_tempo` | 15 logins simultâneos com um argon2 falso e lento: nunca mais de 2 conferências juntas | falha: **15** ao mesmo tempo |
| `test_rajada_de_cadastros_respeita_o_limite` | 20 cadastros simultâneos: 5 × 409 e 15 × 429 | — |
| `test_login_bloqueado_nao_confere_a_senha` | o argon2 não é chamado durante o bloqueio | — |
| `test_ip_bloqueia_senha_espalhada_em_varios_emails` | *password spraying* barrado pelo limite do IP | — |

Os testes de rajada têm a marca `lento`: rodam no CI e podem ser pulados localmente.

**Limites desta defesa** (detalhados em "Limites conhecidos"):

- **O contador fica na memória do processo.** Ele zera a cada deploy, a cada reinício e a cada vez que o plano gratuito acorda o serviço, e não é dividido entre processos.
- **5 senhas erradas bloqueiam o e-mail de outra pessoa por 15 minutos.** É o custo aceito do limite por e-mail.
- **A fila do semáforo não tem tempo máximo de espera.**

## IP atrás de proxy (`X-Forwarded-For` forjado)

O limite por IP da seção anterior depende de uma pergunta que parece simples: **qual é o IP de quem fez o pedido?** Em produção a resposta não é óbvia.

**O problema.** No Render, o pedido não chega direto ao contêiner. Ele passa por intermediários:

```text
cliente → Cloudflare → proxy interno do Render → contêiner da API
```

O contêiner só vê a conexão do último intermediário. Para não perder a origem, cada proxy **acrescenta** um endereço no fim do cabeçalho `X-Forwarded-For`. Só que esse cabeçalho também pode ser escrito por quem manda o pedido, e o que o cliente escreve vai para o **começo** da lista. É como um envelope com carimbos dos correios: os carimbos de cada agência são confiáveis, mas o remetente pode desenhar carimbos falsos antes de postar.

**Os dois erros possíveis:**

| Erro | Consequência |
|---|---|
| Ignorar o cabeçalho e usar o IP da conexão | todos os clientes aparecem com o IP do proxy e **dividem um contador**: 20 falhas de qualquer pessoa bloqueiam o login de todo mundo |
| Confiar no primeiro endereço da lista | o atacante escreve um IP falso diferente a cada pedido e **cada palpite ganha um contador novo**: o limite por IP deixa de existir |

### A defesa: contar do fim

`ip_do_pedido` (`api/regras.py`) recebe quantos proxies são confiáveis (`PROXIES_CONFIAVEIS`) e pega o endereço **nessa posição, contando do fim da lista**. O fim é escrito pelos proxies; o começo, pelo cliente. Se o cabeçalho estiver ausente ou mais curto que o esperado, vale o IP da conexão. O valor padrão é `0` (ignorar o cabeçalho), que é o seguro para rodar sem proxy, como no contêiner local.

### A medição em produção

O número de proxies não está na documentação de forma confiável e pode mudar com a hospedagem, por isso **foi medido**. Uma rota temporária, `GET /diagnostico-ip`, devolvia o IP da conexão, o `X-Forwarded-For` recebido e o IP que o limite usaria. Ela entrou num PR e saiu no seguinte. A rota não exigia login, mas só mostrava a quem perguntava os próprios dados de rede, e ficou no ar apenas durante a medição.

Resultado (endereços trocados por exemplos):

| Pedido | `X-Forwarded-For` que chegou | Cliente na posição |
|---|---|---|
| normal | `203.0.113.7, <Cloudflare>, <proxy interno>` | 3ª a partir do fim |
| com cabeçalho forjado `X-Forwarded-For: 9.9.9.9` | `9.9.9.9, 203.0.113.7, <Cloudflare>, <proxy interno>` | **continua na 3ª** |

O endereço forjado entrou **no começo** e ficou fora da posição lida. Daí `PROXIES_CONFIAVEIS=3`, conferido nos dois casos. O efeito de cada valor possível:

| `PROXIES_CONFIAVEIS` | IP usado pelo limite | Efeito |
|---|---|---|
| 0 ou 1 | proxy interno do Render | todos os clientes dividem um contador |
| 2 | servidor da Cloudflare | clientes do mesmo servidor dividem o contador |
| **3** | **cliente** | **correto** |
| 4 | o que o cliente escrever | o limite por IP deixa de valer |

O erro mais perigoso é o **4** (contar um a mais): nada quebra visivelmente, o login funciona normalmente, e o limite simplesmente para de proteger. Por isso o valor veio de medição, não de suposição.

### Garantia

| Teste (`tests/test_limite.py`) | O que exige |
|---|---|
| `test_ip_do_pedido` (12 casos) | a posição certa contando do fim; cabeçalho ausente, vazio, com espaços, com entradas vazias ou mais curto que o esperado → IP da conexão |
| `test_cabecalho_forjado_nao_troca_o_ip` | com o padrão `0`, trocar `X-Forwarded-For`, `X-Real-IP` e `Forwarded` a cada pedido **não** escapa do limite por e-mail nem do limite por IP |

**Mutação conferida em 16/11/2026:** trocar a leitura do fim pela leitura do primeiro endereço (o erro clássico) derruba **5 dos 12 casos** de `test_ip_do_pedido`.

**🟠 Dependência da hospedagem:** `3` vale para o Render de hoje (Cloudflare + 1 proxy). Mudar de plano, de hospedagem ou pôr um domínio próprio com outro proxy na frente pode mudar a quantidade, e a medição tem de ser refeita.

## Varredura com ZAP e sqlmap

As seções anteriores testam defesas que o projeto já conhecia. A varredura responde à pergunta oposta: **o que uma ferramenta de ataque, sem conhecer o código, encontra?**

**As ferramentas.**

| Ferramenta | O que faz | Analogia |
|---|---|---|
| **OWASP ZAP 2.17.0**, modo passivo | lê as respostas e aponta o que falta (cabeçalhos, cookies, vazamento de informação), sem mandar nada malicioso | vistoriador que só anota |
| **OWASP ZAP**, modo ativo | manda payloads de ataque (injeção, XSS, travessia de caminho…) em toda rota do `/openapi.json`, com o token de uma conta descartável | vistoriador que força as portas |
| **sqlmap 1.10.11** | especialista em injeção de SQL: milhares de variações por campo, inclusive injeção cega por tempo | chaveiro especialista |

**Onde rodou.**

| Rodada | Alvo | Intensidade |
|---|---|---|
| pesada | contêiner local (Docker Compose) | ZAP passivo + ativo; sqlmap `--level=5 --risk=3` (o máximo) |
| leve | produção | ZAP passivo; sqlmap `--level=1 --risk=1 --threads=1 --delay=1` |

A rodada pesada fica no contêiner local por dois motivos. Em produção ela gastaria a cota do plano gratuito e faria o próprio limite de tentativas bloquear o teste. Além disso, o banco local pode ser descartado depois. Em produção, a varredura mirou **só a URL do próprio projeto**, e as contas criadas foram apagadas no fim.

### O laço achar → corrigir → varrer de novo

**Achado.** O ZAP passivo apontou **cabeçalhos de segurança ausentes**. Foi o único achado das duas ferramentas, e ele foi deixado de fora de propósito até a varredura, para testar se ela o encontraria.

| Cabeçalho | O ataque que barra |
|---|---|
| `X-Content-Type-Options: nosniff` | o navegador "adivinhar" que uma resposta é HTML ou script e executá-la (*MIME sniffing*) |
| `Cross-Origin-Resource-Policy: same-origin` | outro site embutir e ler as respostas da API |
| `Strict-Transport-Security` | alguém na mesma rede rebaixar a conexão para HTTP e interceptar o token; o navegador passa a recusar HTTP por um ano |

**Correção.** Um middleware em `api/main.py` acrescenta os três em **toda resposta**, inclusive nas de erro. Ele usa `setdefault`, para não sobrescrever um cabeçalho que alguma rota defina de propósito.

**Re-varredura.** O ZAP passivo rodou de novo, local e em produção: **0 alertas**. O HSTS só tem efeito de verdade em produção, porque o navegador só o respeita em HTTPS.

**Garantia.** `tests/test_cabecalhos.py`: os três cabeçalhos numa rota pública e numa resposta 401. O teste da resposta de erro existe porque é fácil pôr cabeçalho só no caminho feliz.

Ficaram de fora, de propósito: `Content-Security-Policy` e `X-Frame-Options`. Uma política rígida quebraria a documentação interativa (`/docs`), que carrega scripts de fora. Ver "Limites conhecidos".

### O limite de tentativas bloqueou o próprio scanner

Durante o ZAP ativo, as rotas de login e cadastro devolveram **cerca de 330 respostas 429**. O limite da seção "Limite de tentativas" tratou a ferramenta como trataria um ataque de força bruta, e isso é um **achado positivo**: a defesa funciona contra tráfego real, não só nos testes.

A consequência para quem lê o relatório: **nessas duas rotas, o ZAP testou bem menos do que parece**, porque a maior parte dos payloads parou no 429. Elas já estavam cobertas pelos testes da seção do limite e pelo fuzzing (que roda com o limite folgado). As rotas autenticadas de leitura e escrita não têm esse limite e foram varridas por inteiro.

### Injeção de SQL: não injetável

**Resultado.** O sqlmap no nível máximo, contra `/veiculos/{id}` e `/veiculos/placa/{placa}` (as rotas que recebem texto livre do usuário e consultam o banco), concluiu **não injetável**. Na rodada leve em produção, mesmo resultado. A opção `--jwt`, que tenta manipular o token, recebeu **401**: o token é assinado pelo servidor, e alterá-lo invalida a assinatura.

**Por quê: duas camadas, em ordem.**

1. **O schema recusa antes do banco.** O id do caminho é um inteiro entre 1 e 2.147.483.647; a placa tem no máximo 10 caracteres; todo texto passa pelo tipo `Texto`. A maior parte dos payloads morre aí, com **422**: no ZAP ativo foram cerca de 3.300 respostas 422.
2. **A consulta é parametrizada.** O que passa pelo schema chega ao banco **como valor, nunca como código SQL**. O SQLAlchemy envia a consulta e o valor separados, e o PostgreSQL nunca interpreta o valor como comando.

A segunda camada é a que importa de verdade, e foi conferida em 16/11/2026:

| Pedido | Resposta | Camada que barrou |
|---|---|---|
| `/veiculos/1 OR 1=1` | 422 (não é inteiro) | schema |
| `/veiculos/placa/' OR '1'='1' --` | 422 (mais de 10 caracteres) | schema |
| `/veiculos/placa/' OR 1=1--` | **404** (nenhum veículo com essa placa) | consulta parametrizada |

O último payload tem exatamente 10 caracteres, **passa pelo schema e chega ao banco**. Mesmo assim, o banco procura um veículo cuja placa seja literalmente `' OR 1=1--` e não acha nenhum. **O schema reduz a superfície; quem impede a injeção é o parâmetro.** Um schema mais folgado (placa com 50 caracteres) não abriria uma falha. O contrário, montar o SQL com f-string, abriria a falha mesmo com o schema mais rígido. O laboratório de SQL Injection do projeto mostrou isso: numa versão vulnerável, escrita só localmente e nunca commitada, `' OR '1'='1` na placa devolvia **todos os veículos do banco**, de todos os usuários.

### O que a varredura não prova

- **Ausência de achado não é ausência de falha.** ZAP e sqlmap testam padrões conhecidos. Um IDOR, por exemplo, devolve um 200 bem formado e passa pelas duas ferramentas; quem cobre IDOR são os testes de posse.
- As ferramentas e os scripts que as rodam ficam **fora do repositório** (ver "Como reproduzir"). Os números desta seção (330 × 429, 3.300 × 422) vêm dos relatórios de 16/11/2026, gerados na máquina do autor; a tabela das camadas foi reproduzida na nuvem.

## Cadeia de suprimentos

**Cenário.** A maior parte do código que roda no Revisa não foi escrita pelo projeto: bibliotecas Python, a imagem base do Docker, as *actions* do GitHub, as ferramentas de varredura. Se uma delas for adulterada, o ataque não precisa achar falha nenhuma na API. Ele já entra rodando, dentro do pipeline ou do contêiner, com acesso ao que estiver ali (o token do GitHub, os segredos do CI, os dados).

O ponto fraco mais comum é a **referência por nome**. `actions/checkout@v5` ou `python:3.14-slim` parecem fixos, mas **uma tag é um ponteiro que o dono pode mover**. Quem controla o repositório, ou quem roubou a credencial do dono, aponta a mesma tag para outro código, e todo pipeline que usa a tag baixa a versão nova sem perceber.

### O caso da `trivy-action` (março de 2026)

Não é hipótese. Em 19/03/2026, atacantes com uma credencial roubada **reescreveram quase todas as tags de versão** da `aquasecurity/trivy-action`, a *action* oficial do scanner trivy, para apontar a um código que roubava os segredos do pipeline. A varredura legítima rodava depois, e por isso o log parecia normal. Quem usava a *action* por tag rodou o código malicioso; **quem usava por SHA de commit não foi afetado**. No mesmo episódio também foi publicado um binário malicioso do próprio trivy (versão 0.69.4).

O Revisa usa o trivy para varrer a imagem. O incidente decidiu como ele é instalado (abaixo).

### As defesas

| O quê | Como é referenciado | Por quê |
|---|---|---|
| *Actions* do GitHub (`checkout`, `setup-python`) | **SHA do commit**, com a versão num comentário (`@fbc6f39… # v5.1.0`) | um SHA aponta para um conteúdo específico e não pode ser movido |
| gitleaks e trivy no CI | **binário com versão fixa e SHA-256 conferido** antes de rodar (`sha256sum --check`); se o arquivo mudar, o job falha | dispensa *actions* de terceiros, que receberiam o token do pipeline |
| Imagem do ZAP | **digest** (`ghcr.io/zaproxy/zaproxy@sha256:9624…28af`) | o digest é o hash do conteúdo da imagem; a tag `stable` muda a cada versão |
| sqlmap | pacote do PyPI com SHA-256 conferido, num ambiente Python separado, fora do repositório | a ferramenta de ataque não se mistura às dependências da API |
| Token do pipeline | `permissions: contents: read` no workflow | mesmo que um passo seja comprometido, o token não consegue escrever no repositório |

**O limite do checksum.** O SHA-256 garante que o arquivo baixado é **o mesmo que foi escolhido**, mas não que a escolha foi boa: quem tivesse fixado o checksum do trivy 0.69.4 teria fixado o binário malicioso. Por isso a regra do projeto é **escolher uma versão que já tenha semanas de uso público** e só então fixar o checksum. A versão do trivy no CI é a 0.76.1.

### O que as verificações já barraram

Estas ferramentas rodam no CI a cada push, e um achado bloqueia o merge:

| Verificação | Achado | Correção |
|---|---|---|
| **pip-audit** (bibliotecas com vulnerabilidade publicada) | 2 CVEs, em `dnspython` e `opentelemetry-api` | versões atualizadas no `requirements.txt` (PR #9) |
| **trivy** (pacotes dentro da imagem Docker) | 7 vulnerabilidades HIGH, todas no `pip` que vinha embutido na imagem base | o `pip` saiu da imagem final (ele só é usado no estágio de build) e os pacotes do sistema são atualizados no build (PR #9) |
| **gitleaks** (segredos no código e no histórico) | as regras padrão **não pegaram** uma URL de banco com senha num commit de teste | regra própria `url-com-senha` no `.gitleaks.toml`, no pre-commit e no CI (PR #4) |
| **gitleaks**, de novo | as regras padrão também não pegariam uma linha `NOME_SENHA=valor`, o formato do arquivo local das contas de teste em produção (fora do Git, pelo `.gitignore`) | regra própria `variavel-senha` (Fase 4): testada com dois arquivos que devem ser barrados e quatro que não (`SENHA_ERRADA = "..."` em teste, valor entre `<>`, citação em texto); o histórico inteiro continua limpo |

O segundo achado mostra o princípio por trás da correção: **o que não está na imagem não pode ser explorado**. A API não precisa instalar pacotes em produção, então o instalador de pacotes saiu.

O **Dependabot** abre PRs semanais com atualizações de bibliotecas e *actions*, inclusive trocando os SHAs fixados. Cada PR passa pelo CI inteiro antes de qualquer merge.

### O que ainda está por tag

- As imagens base `python:3.14-slim` e `postgres:16-alpine` ainda são referenciadas por tag, sem digest.
- Como o build atualiza os pacotes do sistema, a imagem depende do dia em que foi construída. A rede de segurança é o trivy, que varre a imagem final a cada build.
- Os ganchos do pre-commit (ruff, gitleaks) não são atualizados pelo Dependabot.

## Sessão: renovação com rotação e logout

**Cenário.** Até a Fase 2, o login devolvia só um token de 30 minutos e não havia logout: um token copiado (celular perdido, log de proxy, aparelho compartilhado) valia até expirar, e sair do app não derrubava nada no servidor. Com o token de renovação, que dura semanas, o risco cresce. O atacante tentaria:

1. **Usar um token de renovação copiado** para manter a sessão aberta por tempo indefinido, em paralelo com o dono.
2. **Disparar duas renovações ao mesmo tempo** com o mesmo token, para ganhar um par de tokens próprio sem ser notado.
3. **Ler o banco** (backup vazado, injeção futura) e usar os tokens guardados lá.
4. **Continuar usando o token de acesso depois do logout** do dono.
5. **Montar um token com o `sid` de outra pessoa**, caso consiga assinar (segredo vazado), ou com o `sid` em outro formato.
6. **Adivinhar tokens de renovação** em volume, pela rota pública de renovação.
7. **Abrir sessões sem fim** com a senha certa, para encher a tabela.

**O que foi feito.** Migração `434945a6f06e` com as tabelas `sessoes` e `tokens_renovacao`, as rotas `POST /login/renovar` e `POST /logout`, e 49 testes em `test_sessoes.py`, que conferem o banco depois de cada resposta (sessão revogada, token marcado como usado, hash gravado, sessões apagadas). Os tokens forjados de `test_auth.py` passaram de 11 para 16 (sem `sid`, `sid` em texto, `sid` de sessão inexistente, `sid` e `sub` gigantes).

**Defesa.**

- **Rotação com detecção de reuso:** cada renovação marca o token como usado (`usado_em`) e entrega outro. Um token já usado que volta é sinal de cópia: a sessão inteira fecha (`revogada_em`), derrubando o ladrão e o dono, que entra de novo com a senha. Sem tolerância para duas renovações seguidas (decisão D3); o app renova uma vez por vez.
- **Trava de linha na renovação:** a renovação acha a sessão pelo hash, trava a linha da sessão (`SELECT ... FOR UPDATE`) e só então lê o token. Na rajada, a segunda renovação espera a primeira gravar e cai no caso de reuso, em vez de também ganhar um par.
- **Mesma ordem de travas no login e na renovação:** a primeira versão travava o token antes da sessão, e o login que apaga uma sessão antiga trava a sessão antes do token (pelo `ON DELETE CASCADE`). A revisão independente apontou o risco, e um teste reproduziu: a renovação morria com `OperationalError` (deadlock), que vira 500. Hoje os dois travam a sessão primeiro; o mesmo teste passa a receber 401.
- **Logins da mesma conta em fila:** o login trava a linha do usuário (`FOR NO KEY UPDATE`, que não bloqueia o cadastro de veículos dele) antes de contar as sessões; sem isso, dois logins simultâneos com 10 sessões abertas deixariam 11.
- **`Cache-Control: no-store`** nas respostas do login e da renovação, que trazem tokens.
- **Só o hash no banco:** o token de renovação tem 256 bits sorteados (`secrets.token_urlsafe(32)`); o banco guarda o SHA-256 dele. Com essa entropia, um hash rápido basta (não há o que adivinhar), e quem lê o banco não tem o token.
- **Token de acesso amarrado à sessão:** o JWT leva o `sid`, obrigatório e número inteiro; o `sessao_atual` busca a sessão com o id **e o dono no mesmo `WHERE`** e confere se continua aberta. Logout, reuso, prazo vencido ou usuário apagado derrubam o token de acesso na hora, sem esperar os 15 minutos.
- **Prazos:** 30 dias sem uso e teto de 90 dias depois do login. O `CHECK ck_sessoes_prazos` garante que o prazo sem uso nunca passa do teto, e a renovação nunca empurra o prazo além dele.
- **Mesma resposta para todo 401 da renovação:** token desconhecido, usado, de sessão fechada ou vencida dão o mesmo `Sessão inválida.`. O formato é conferido antes (`^[A-Za-z0-9_-]{43}$`): byte nulo, acento ou texto gigante dão 422 sem tocar no banco.
- **Limite por IP na renovação:** 20 falhas em 15 minutos dão 429; renovações certas não contam.
- **Até 10 sessões por conta:** o login trava a linha do usuário, apaga as sessões fechadas e vencidas e fecha a mais antiga se passar de 10.
- **Usuário apagado leva as sessões:** `ON DELETE CASCADE` nas duas chaves.
- O reuso fica registrado no log (`Token de renovação reusado: sessão N revogada`), sem o token.

**Garantia.** Mutações medidas em 16/12/2026, rodando `test_sessoes.py`, `test_auth.py` e `test_migracoes.py` (com os testes lentos): 24 mutações, 22 derrubam testes.

| Mutação | Testes que caem |
|---|---|
| Sem detecção de reuso (token usado aceito) | 4 |
| Token não marcado como usado na renovação | 5 |
| Renovação sem a trava da sessão | 2 (a rajada passa as duas renovações; o teste do deadlock deixa de esperar) |
| Trava do token antes da sessão (a ordem da primeira versão) | 1 (`test_renovacao_enquanto_o_login_apaga_a_sessao`: deadlock, `OperationalError`) |
| Login sem a trava do usuário | 1 |
| Sessão buscada sem o dono no `WHERE` | 1 (`sub` de um usuário com o `sid` de outro) |
| Sessão revogada aceita / vencida aceita | 3 / 2 |
| Renovação passa do teto / não empurra o prazo / regrava o teto de 90 dias | 2 / 1 / 1 |
| Token puro no banco (sem o hash) | 2 |
| Renovação sem limite por IP / renovação certa contando no limite | 1 / 1 |
| Sem o limite de 10 sessões | 1 |
| Login não apaga as sessões fechadas | 1 |
| Logout sem revogar | 2 |
| `sid` em texto aceito | 3 |
| Sem a checagem de faixa dos ids do token | 6 (sem ela, `sid` ou `sub` acima do `INTEGER` chegam ao banco) |
| Reuso sem o aviso no log | 1 |
| Login sem `no-store` / renovação sem `no-store` | 47 (o teste confere o cabeçalho em todo login) / 1 |
| Logout sem o dono no `WHERE` | **0** |
| `sid` fora da lista de campos obrigatórios do JWT | **0** |

As duas últimas são mutações equivalentes. No logout, o `sessao_atual` já confirmou que a sessão é do dono antes de a rota rodar; o dono no `WHERE` do `UPDATE` fica como segunda barreira, pela regra do projeto. Sem o `sid` na lista do `require`, um token sem `sid` cai no `KeyError` da leitura e dá o mesmo 401; a lista fica para deixar a regra explícita.

**Revisão independente.** Duas revisões com contexto limpo (técnica e funcional), sem Crítico nem Alto. Corrigidos a partir delas: a ordem das travas (deadlock reproduzido antes da correção), o `FOR NO KEY UPDATE` no login, o `no-store`, o teste que não conferia o teto de 90 dias e o guia do app (não repetir renovação sem resposta, 429 sem gastar o token, logout com token de acesso vencido).

## Exclusão da conta

**Cenário.** Até a Fase 4, o usuário não tinha como apagar os próprios dados (LGPD), e as contas de teste em produção só saíam direto pelo banco. Uma rota que apaga tudo é, ela mesma, um alvo. O atacante tentaria:

1. **Apagar a conta de outra pessoa** com um token forjado, de sessão fechada ou com o `sid` de outra conta.
2. **Apagar a conta com um token copiado**, sem saber a senha (celular destravado, aparelho compartilhado).
3. **Descobrir a senha pela rota**, testando senhas em volume com um token válido.
4. **Deixar lixo ou derrubar a rota** cadastrando veículo, orçamento ou item no mesmo instante da exclusão (corrida entre o `DELETE` dos filhos e o do pai).
5. **Ganhar uma sessão de uma conta que acabou de ser apagada**, fazendo login no meio da exclusão.
6. **Mandar corpo malformado** (senha gigante, campo extra, tipo errado) para causar 500 ou gastar argon2 à toa.

**O que foi feito.** Rota `DELETE /usuarios/me`, sem migração, com a senha no corpo (decisão D2), 403 para senha errada e limite de 5 tentativas por conta (D3), exclusão imediata e definitiva (D4). `test_exclusao_conta.py` confere o banco tabela por tabela (usuário, sessões, tokens, veículos, oficinas, orçamentos, itens, manutenções e, até a Fase 5, a tabela `alertas` antiga) depois de cada resposta. A tabela saiu na Fase 5 (ver "A tabela `alertas` saiu"); desde então as duas mutações de alertas antigos da tabela abaixo não existem mais.

**Defesa.**

- **Token e senha:** a rota exige o token de acesso (`sessao_atual`, sessão aberta e do dono) **e** a senha. Senha errada dá 403 e não apaga nada.
- **Limite por conta, antes do argon2:** `tentativas.tentar` com a chave da conta, 5 a cada 15 minutos; o 429 sai sem conferir a senha, então nem a senha certa passa durante o bloqueio.
- **Uma transação, travas em ordem fixa:** trava o usuário, depois os veículos, depois os orçamentos (`SELECT ... FOR UPDATE`), e só então apaga, dos filhos para o pai. Um cadastro concorrente da mesma conta espera a trava e, quando ela solta, cai na chave estrangeira (422) ou não acha mais o orçamento (404). Sem as travas, o cadastro que entra entre o `DELETE` dos filhos e o do pai quebra a chave estrangeira da exclusão (409).
- **Mesma ordem de travas na criação de orçamento:** o `INSERT` de orçamento trava veículo e oficina pelos gatilhos da chave estrangeira, numa ordem que depende do nome interno de cada gatilho. A revisão independente apontou que, se no banco de produção a oficina viesse antes, criar um orçamento no mesmo instante da exclusão poderia dar deadlock (500). Hoje a criação trava o veículo já na consulta (`FOR KEY SHARE`, que não bloqueia outras leituras nem outros orçamentos do mesmo veículo); a ordem fica veículo → oficina dos dois lados, e o orçamento que esperou a exclusão recebe 404.
- **Dono no `WHERE` de cada `DELETE`:** veículos, oficinas e orçamentos apagados são só os da conta do token; a conta vizinha é conferida intacta.
- **Login no meio da exclusão:** `abrir_sessao` confere se a conta ainda existe depois de travar a linha; se sumiu, o login dá 401. Antes, a sessão nova batia na chave estrangeira e virava 500.
- **Erro do banco vira 409**, com `rollback`: a exclusão é tudo ou nada.
- **Corpo com `extra="forbid"` e senha de no máximo 128 caracteres:** campo extra, tipo errado ou senha gigante dão 422 sem ecoar a senha e sem gastar argon2.

**Garantia.** Mutações medidas em 17/12/2026, rodando `test_exclusao_conta.py`, `test_sessoes.py`, `test_auth.py`, `test_orcamentos.py` e `test_status.py` (214 testes): 22 mutações, as 22 derrubam testes. A primeira rodada achou uma sem teste (o tratamento do erro do banco); o teste `test_falha_do_banco_desfaz_tudo_com_409` foi criado e a mutação, medida de novo.

| Mutação | Testes que caem |
|---|---|
| Sem conferir a senha / senha errada com 401 | 3 / 2 |
| Sem limite de tentativas / argon2 antes do 429 | 2 / 1 |
| Sem a trava do usuário / dos veículos / dos orçamentos | 2 / 1 / 1 (os testes de corrida recebem 409) |
| Criação de orçamento sem travar o veículo | 1 (o orçamento que esperou recebe 422 em vez de 404) |
| Sem apagar alertas antigos / pelo item / manutenções / itens / oficinas | 1 / 1 / 2 / 4 / 5 |
| Oficinas sem o dono no `WHERE` / veículos sem o dono no `WHERE` | 9 / 9 |
| Sem checar a conta antes da senha / depois da trava | 1 / 1 |
| Erro do banco sem virar 409 | 1 |
| Login sem checar a conta apagada | 2 |
| Corpo sem `extra="forbid"` / senha sem teto de 128 | 1 / 1 |

Uma 23ª mutação ("orçamentos de qualquer veículo", sem o dono na subconsulta) derrubou 1 teste e o detector de lixo, mas **comitou**: apagou os orçamentos do seed do banco de teste. O banco foi recriado do `schema.sql` + `seed.sql`, e essa mutação saiu da rodada repetível.

**Revisão independente.** Uma revisão com contexto limpo (técnica e funcional), sem Crítico nem Alto. Corrigidos a partir dela: a ordem das travas na criação de orçamento (deadlock possível, conforme a ordem dos gatilhos no banco), alertas antigos ligados pelo item, testes que contam por ids guardados antes da exclusão. Ficaram registrados como limitação: `PATCH` de veículo no instante em que ele é apagado (hipótese, anterior a esta mudança) e a sessão não ser conferida de novo dentro da transação (quem apaga precisa da senha de qualquer jeito).

### A tabela `alertas` saiu (Fase 5)

**Cenário.** A tabela `alertas` veio do modelo original e nunca foi usada: os alertas são calculados a cada consulta. Ela não guardava nada útil, mas obrigava a exclusão de conta a limpar linhas dela (senão uma linha esquecida travaria a exclusão) e fazia o `--autogenerate` do Alembic propor apagá-la. O risco de tirar a tabela: deixar algum trecho do código ainda apontando para ela, e aí **toda** exclusão de conta viraria 500 em produção.

**O que foi feito.** Migração `b7e3c1d9a5f2`: apaga a tabela e os tipos `tipo_alerta` e `severidade_alerta` (autorizado pelo Wellington em 17/12/2026, com 0 linhas contadas no Neon e backup antes do merge). No mesmo PR saíram a limpeza da tabela na exclusão de conta, o insert do `seed.sql` e as linhas do `schema.sql` e do `modelo.dbml`. A migração foi testada numa cópia do banco de teste com os 12 alertas do seed: subir, descer (a tabela volta vazia, com os mesmos nomes de restrições, índice, colunas e comentário) e subir de novo. O esquema migrado foi comparado, linha a linha, com o de um banco novo criado pelo `schema.sql`: nenhuma diferença.

**Defesa.** O `test_migracoes.py` confere que a tabela e os dois tipos não existem no banco de teste (que o CI cria pelo `schema.sql`) e que a migração recria os nomes antigos na volta. Os testes da exclusão de conta passam pelo `DELETE` de verdade: um trecho que ainda toque na tabela derruba a rota.

**Garantia.** Mutações medidas em 17/12/2026, uma por vez:

| Mutação | Testes que caem |
|---|---|
| Exclusão de conta ainda apaga da tabela `alertas` | 9 (`test_exclusao_conta.py`) |
| Tabela `alertas` continua no banco / tipo `tipo_alerta` / tipo `severidade_alerta` | 1 / 1 / 1 |
| Migração sem o nome do índice ao recriar a tabela | 1 |
| `schema.sql` com a versão anterior do Alembic | 1 |

## Catálogo público, login pelo navegador e CORS

**Cenário.** Um aplicativo de terceiros (o primeiro foi um cliente em Expo Snack, que roda também no navegador) precisa listar o catálogo de categorias sem login e, depois, cadastrar e entrar pelo `POST /usuarios` e `POST /login`. O navegador só entrega a resposta de outro domínio se a API autorizar por CORS. Uma autorização larga demais (todos os métodos, o cabeçalho `Authorization`, credenciais) deixaria qualquer site chamar as rotas do usuário a partir do navegador dele.

**O que foi feito.** `GET /categorias` é a única rota de dados sem token. Devolve só `id`, `nome`, `grupo`, `intervalo_km` e `intervalo_meses` (`response_model` como lista branca); os preços de referência ficam de fora. A ordem é alfabética com acentos (collation `und-x-icu` fixada na consulta): sem ela, a ordem dependia da configuração de cada servidor, e o PostgreSQL do CI, com outra collation, derrubou o teste de ordem. O catálogo é compartilhado e não tem dono, então não há IDOR possível.

**Defesa.** `CORSMiddleware` com `allow_origins=["*"]`, `allow_methods=["GET", "POST"]`, `allow_headers=["Content-Type"]`, `expose_headers=["Retry-After"]` e `allow_credentials=False`.

- O navegador de outro site consegue ler o catálogo e mandar JSON para o cadastro e o login. Isso não abre nada novo: qualquer pessoa já fazia esses mesmos pedidos por fora do navegador (curl, script), e o limite de tentativas (429) continua valendo por IP e por e-mail.
- **O cabeçalho `Authorization` continua bloqueado** para qualquer origem fora da lista `CORS_ORIGENS`, que é vazia em produção (o pedido de verificação recebe 400; ver "App Expo: CORS por origem"), e o token não vai em cookie (`allow_credentials=False`). Por isso nenhum site consegue usar o token de ninguém pelo navegador: as rotas com dono continuam fechadas para outras origens, inclusive os `POST` de veículo, orçamento e item.
- `PATCH`, `PUT` e `DELETE` continuam bloqueados.
- O `Retry-After` do 429 fica legível para o aplicativo, que mostra quanto tempo falta.

Aplicativos nativos não passam por CORS: para eles a proteção continua sendo o token.

**Garantia.** `tests/test_categorias.py` (10 testes). Mutações medidas em 29/11/2026:

| Mutação | Resultado |
|---|---|
| `allow_headers=["*"]` | 1 teste cai (`Authorization` liberado) |
| `allow_methods=["*"]` | 1 teste cai (`PATCH`/`DELETE` liberados) |
| `allow_methods=["GET"]` (sem `POST`) | 1 teste cai (login e cadastro bloqueados no navegador) |
| sem `expose_headers` | 1 teste cai |
| `allow_headers=[]` (sem `Content-Type`) | **nenhum cai**: o Starlette sempre libera os cabeçalhos da lista segura do CORS, que inclui `Content-Type` (mutação equivalente; a linha fica explícita para documentar a intenção) |
| `allow_credentials=True` | 3 testes caem |
| origem diferente de `*` | 1 teste cai |
| ordem pela collation `C` em vez da `und-x-icu` (acentuados no fim da lista) | 1 teste cai |
| sem `response_model` | **nenhum cai**: hoje o model tem as mesmas 5 colunas do schema (mutação equivalente). O teste da lista branca passa a valer no dia em que a tabela ganhar uma coluna nova |

## App Expo: CORS por origem e sessão no aparelho

**Cenário.** O app Expo roda no navegador durante o desenvolvimento (`npx expo start --web`, em `http://localhost:8081`) e precisa mandar o token. Até aqui o CORS não liberava o cabeçalho `Authorization` para ninguém. Liberar para todo mundo deixaria qualquer site usar um token que o próprio site tivesse. No aparelho, o risco é outro: guardar o token de renovação onde outro código lê, ou renovar duas vezes ao mesmo tempo. A API trata isso como cópia do token (decisão D3) e derruba a sessão. Quem atacaria tentaria:

1. Um site com origem parecida com a da lista (`http://localhost:8081.atacante.example`, `https://localhost:8081`, `http://127.0.0.1:8081`, `null`) mandando `Authorization` ou `DELETE`.
2. Uma lista mal configurada em produção (`*`, origem com caminho, maiúsculas) liberando tudo.
3. Ler o token de renovação guardado no navegador (`localStorage`) por XSS ou por uma extensão, ou achá-lo em log.
4. Um app que renova em paralelo e desloga o próprio usuário, ou que repete uma renovação sem resposta e, com isso, fecha a sessão como reuso.

**O que foi feito.**
- **Na API:** `CorsPorOrigem` (`api/main.py`) escolhe entre dois `CORSMiddleware` pela origem exata do pedido. A lista vem de `CORS_ORIGENS` (`api/config.py`) e é validada na subida: só `http(s)://host[:porta]` em minúsculas. Sem a variável, a lista fica vazia, que é o caso de produção.
- **No app** (`app/`, Expo SDK 58), o `ClienteApi` (`app/src/sessao/cliente.ts`) segue as regras de "Para o app" do README.
- Plano aprovado pelo Wellington em 18/12/2026, com o ajuste do CORS por lista fixa.
- O fluxo inteiro rodou contra a API local com a origem `http://localhost:8081`, numa conta de teste apagada no fim: cadastro, login, perfil, renovação com rotação, logout, sessão perdida, token antigo recusado e exclusão da conta. Todas as respostas voltaram com `Access-Control-Allow-Origin: http://localhost:8081`.

**Defesa.**
- **Origem fora da lista:** fica no CORS público (sem `Authorization`, sem `PATCH`/`DELETE`, preflight 400). A origem da lista recebe `Authorization`, `PATCH` e `DELETE`, nunca credenciais, com `Vary: Origin`.
- **Lista inválida:** a API não sobe.
- **Token de acesso só na memória.** O token de renovação fica no `expo-secure-store` no celular e só na memória na web. O ESLint proíbe `localStorage`, `sessionStorage`, `indexedDB`, `document.cookie` e `console` no código do app.
- **Renovação em fila única:**
  - o token novo é guardado antes de repetir o pedido;
  - a renovação sem resposta não é repetida (a sessão é perdida e o app pede a senha);
  - 429 mantém o token e bloqueia novas renovações até o `Retry-After`;
  - 401, 422 ou 500 na renovação apagam o token.
- **Logout:** espera a renovação em andamento; com 401, renova e repete o logout. Só apaga o token com o 204 ou quando a API confirma que a sessão já não vale; com 429, erro do servidor ou sem rede, mantém a sessão.
- **Ao abrir o app:** só a sessão perdida manda para o login; os outros erros mostram "Tentar de novo" e mantêm o token (a sessão não fica órfã no servidor).
- **Envio duplo:** os formulários ignoram o segundo envio enquanto o primeiro não termina.
- **Revisão independente:** nenhum achado crítico ou alto. Dois médios corrigidos: o logout apagava o token sem fechar a sessão (com 5xx ou sem rede) e a abertura do app mandava para o login com 429. Três baixos corrigidos: o `Retry-After` não era respeitado, o logout não esperava a renovação em andamento e o Enter duas vezes enviava duas vezes. A hipótese de um 401 atrasado apagar a sessão nova não procede: a conferência do token usado faz o pedido repetir com o token novo.
- **Dependências do app:**
  - `package-lock.json` versionado;
  - `npm ci --ignore-scripts` no CI, com o script do `@parcel/watcher` negado no `package.json` (`allowScripts`);
  - `npm audit` com a lista de exceções por GHSA (`app/scripts/auditoria.mjs`);
  - Dependabot semanal;
  - `actions/setup-node` fixado por SHA conferido (v7.2.0).

**Garantia.** `tests/test_cors_aplicativo.py` (45 testes), `tests/test_tipos_do_app.py` (6) e `app/testes` (57 testes do jest). Mutações medidas em 18/12/2026, uma por vez, depois das correções da revisão: 27 no total (7 na API, 20 no app), e todas derrubam testes ou o lint. Três sobreviveram na primeira medição e passaram a cair depois de o teste ganhar um caso novo (marcadas abaixo).

| Mutação | Resultado |
|---|---|
| API: todas as origens no CORS do app | 29 testes caem |
| API: origem comparada pelo começo (`startswith`) | 4 caem |
| API: CORS do app com credenciais | 6 caem |
| API: CORS público com `Authorization` | 8 caem |
| API: CORS do app sem `PATCH` e `DELETE` | 2 caem |
| API: a variável aceita origem fora do formato | 5 caem |
| API: lista padrão não vazia (sem a variável) | 1 cai |
| App: sem fila única na renovação | 1 cai |
| App: renovação sem resposta repetida | 1 cai |
| App: 429 na renovação apaga a sessão | 2 caem |
| App: recusa da renovação não apaga o token | 4 caem |
| App: não guarda o token de renovação novo | 14 caem |
| App: ignora o vencimento do token de acesso | 1 cai |
| App: logout com 401 não renova / engole o 429 e apaga o token / apaga com erro do servidor / não espera a renovação em andamento | 2 / 1 / 1 / 1 caem |
| App: renovação ignora o `Retry-After` | 1 cai |
| App: abrir o app com 429 manda para o login | 3 caem |
| App: 401 depois de renovar não encerra a sessão | 1 cai |
| App: cofre do celular sem `SecureStore` | 1 cai |
| App: cofre da web no `localStorage` / token no `console` | o ESLint acusa 1 erro em cada |
| App: tipo da sessão diferente do da API | 1 teste do pytest cai |
| App: pedido não espera a renovação em andamento | sobreviveu na primeira medição (só custava um pedido a mais com o token velho); com o teste novo, 1 cai |
| App: todo 401 renova, sem conferir o token usado | sobreviveu na primeira medição (custava uma renovação a mais, válida); com o teste novo, 1 cai |
| App: 401 tardio não espera a segunda renovação em andamento | sobreviveu na segunda medição; o teste novo mostra o efeito (o pedido repete com o token vencido e a sessão é perdida); 1 cai |

Vulnerabilidades aceitas no npm, todas moderadas, em ferramentas de build e de teste: GHSA-g3hv-75wg-m249 e GHSA-c859-jr93-m5j4 (`minimatch`, via `@expo/fingerprint`), GHSA-3g3m-2fjr-6pw4, GHSA-qxr8-q827-836c e GHSA-c6wh-w8c3-cv3g (`glob`, via jest). Todas dependem de padrões de arquivo controlados por quem ataca; aqui os padrões vêm da configuração do repositório. A "correção" do npm rebaixaria o Expo para o SDK 52 ou o `jest-expo` para o 56.

## App Expo: telas de veículos e oficinas

**Cenário.** As telas novas mostram e mandam dados do usuário. Quem atacaria, ou o próprio app com defeito, poderia:
- abrir uma tela com dados sem sessão, pelo endereço (`/veiculos/5`, `/oficinas/nova`), porque o `expo-router` aceita rota que não foi declarada no guard;
- montar outro caminho da API pela URL do app (`/veiculos/1%2Forcamentos`, `/veiculos/abc`), já que o id vira parte do caminho;
- gravar no banco um texto como `<img src=x onerror=...>` (marca, modelo, nome da oficina) para ele rodar na tela de quem lê;
- duplicar dados com dois toques (dois cadastros, duas páginas na lista) ou misturar na lista uma página antiga que chega depois de recarregar.

**O que foi feito.** Telas de lista paginada, cadastro, edição e exclusão de veículo; lista e cadastro de oficina (`app/src/app/veiculos`, `app/src/app/oficinas`). Nenhuma mudança na API.

**Defesa.**
- Todas as telas com dados ficam dentro do `Stack.Protected` da sessão. Sem sessão, qualquer endereço abre no login e nenhum pedido sai. O teste lê as telas da pasta `src/app`: uma tela nova entra no teste sozinha.
- O id da URL passa por `lerId` (só inteiro positivo, até 2147483647) antes de entrar no caminho; fora disso a tela mostra "Veículo não encontrado." sem chamar a API. A posse continua na API (404 para veículo de outra pessoa).
- Texto da API só em `Text` do React Native, sem `WebView` nem HTML.
- `useEnvio` ignora o segundo envio enquanto o primeiro não termina; "Voltar" fica bloqueado durante o envio, e o fim do envio só navega se a tela ainda estiver aberta (sem isso, um salvar lento levava o usuário uma tela a mais para trás e parecia cancelado, convidando a cadastrar de novo).
- A lista ignora um segundo "Carregar mais" em andamento, descarta a página de uma carga anterior a uma recarga (contador de geração) e não repete item que reaparece na página seguinte.
- Os limites do formulário (tamanhos, anos, quilometragem, padrão do telefone) ficam em `app/src/dados/limites.ts`, e o `test_tipos_do_app.py` compara cada um com a API.
- A placa (dado pessoal) continua sem sair da API; na edição, em branco, não vai no corpo.

**Garantia.** `app/testes/veiculos.test.tsx`, `hooks.test.tsx` e `formularios.test.ts`, com os testes de tela rodando as rotas de verdade contra uma API falsa em memória (141 testes do jest no total, estáveis com `CI=1` e em ordem embaralhada). Fluxo conferido também no Edge contra a API local. Revisão independente: nenhum achado crítico ou alto; o médio ("Voltar" durante o envio) e os baixos (limites do formulário, carregamento sem saída no detalhe) foram corrigidos, e as três sugestões aceitas. Mutações medidas em 18/12/2026, uma por vez, depois das correções: 25, e as 25 derrubam testes. A mutação "lista só carrega no evento de foco" foi trocada pela realista "lista com `useFocusEffect`": a primeira não muda nada no navegador nem no jest (o evento `focus` dispara depois do login); a segunda deixa a lista em "Carregando..." no navegador e derruba 1 teste.

| Mutação | Efeito |
|---|---|
| Tela de cadastro de veículo / de oficinas fora do guard | 1 / 2 caem |
| Id da URL sem validação / sem teto | 18 / 1 caem |
| Paginação nunca termina / página seguinte substitui a lista / item repetido entre páginas | 2 / 4 / 1 caem |
| Placa em branco vai no corpo | 3 caem |
| Sem a regra do ano do modelo / elétrico com cilindrada | 2 / 1 caem |
| Oficina manda texto vazio em vez de `null` | 2 caem |
| Apagar sem confirmação | 3 caem |
| Lista não recarrega ao voltar / lista com `useFocusEffect` | 5 / 1 caem |
| Dois "Carregar mais" seguidos / página antiga entra na lista | 1 / 1 caem |
| Envio duplo do formulário | 1 cai |
| "Voltar" livre durante o envio / fim do envio navega fora da tela | 1 / 1 caem |
| Detalhe sem "Tentar de novo" | 1 cai |
| Telefone sem o padrão da API / ano fora da faixa da API | 1 / 2 caem |
| Limite do app diferente da API | 1 teste do pytest cai |
| Tipo de veículo / combustível diferente da API | 1 teste do pytest cai em cada |

## App Expo: orçamentos e alertas

**Cenário.** A decisão de aprovar um orçamento é irreversível e depende do que a tela mostra. Quem atacaria, ou o próprio app com defeito, poderia:

1. fazer o dono aprovar sem ver os alertas (rede falhando na hora de carregá-los);
2. deixar o conteúdo mudar entre a leitura e o "Confirmar";
3. ler um valor digitado de outro jeito (`1.500` virar um e cinquenta);
4. montar outro caminho da API pelos ids da URL do app;
5. abrir uma tela de orçamento sem sessão.

**O que foi feito.** Telas de orçamento, item, alertas e comparação (`app/src/app/veiculos/[id]/orcamentos`, `app/src/orcamentos`). Nenhuma mudança na API: posse e estado continuam decididos no servidor.

**Defesas.**

- Detalhe, alertas e comparação carregam juntos; sem os três não há botão de decisão.
- Com a confirmação aberta, os itens não abrem; ao voltar de outra tela, tudo é buscado de novo; recusa da API recarrega a situação real.
- Valor no formato brasileiro, ambíguo é recusado, enviado como texto (`app/src/dados/valores.ts`).
- Todo id da URL passa por `lerId`; toda tela nova está dentro do `Stack.Protected`.
- Texto da API (mensagem de alerta, descrição, oficina) só em `Text`.

**Garantia.** `app/testes/orcamentos.test.tsx` e `orcamentosFormulario.test.ts` (200 testes do jest no total, com `CI=1`), `test_tipos_do_app.py` (contrato com a API). Fluxo conferido com as telas contra a API local, do cadastro à aprovação, sem nenhum erro da API. Revisão independente: nenhum achado crítico ou alto; três baixos corrigidos (confirmação que sobrevivia a uma mudança, orçamento repetido ao sair durante o envio, tela velha depois de falha ao apagar) e um registrado como limitação (aprovação sem versão). Mutações medidas em 22/12/2026, uma por vez, depois das correções: 16, e as 16 derrubam testes. A do recarregamento depois do 409 sobreviveu na primeira medição, porque a API falsa devolvia o mesmo objeto em memória; ela passou a devolver cópias.

| Mutação | Efeito |
|---|---|
| `1.500` lido como decimal | testes caem |
| Decidir sem os alertas | testes caem |
| Aprovar ou recusar sem confirmação | testes caem |
| Ações visíveis em orçamento decidido; aprovar sem item | testes caem |
| Não recarregar depois do 409 ou da falha ao apagar; não recarregar ao voltar | testes caem |
| Item aberto durante a confirmação; "Nova oficina" liberado durante o envio | testes caem |
| `id_oficina` enviado sem mudança; id da URL sem `lerId` | testes caem |
| Formulário aberto em orçamento decidido; data futura aceita | testes caem |
| Tela nova fora do guard | testes caem |

## Limites conhecidos

O que **não** está resolvido, de propósito ou por enquanto. Cada linha é um risco aceito com motivo, não um esquecimento.

| Limite | Risco | Quando resolver |
|---|---|---|
| 🟠 Contador de tentativas na memória do processo | zera a cada deploy, reinício ou vez que o plano gratuito acorda o serviço; não é dividido entre processos (só vale com uma instância) | armazenamento externo, quando houver mais de uma instância |
| 🟠 `PROXIES_CONFIAVEIS` depende da hospedagem | se a cadeia de proxies mudar, o limite por IP passa a dividir contador (a menos) ou a aceitar IP forjado (a mais) | medir de novo a cada mudança de hospedagem, plano ou domínio |
| 🟡 Exclusão de conta sem volta | a conta some na hora (D4); quem tiver o token **e** a senha apaga tudo, sem prazo de arrependimento. Os dados ainda ficam no histórico de restauração do Neon até o prazo dele vencer | aceito; prazo de arrependimento se o produto pedir |
| 🟡 5 senhas erradas bloqueiam o e-mail de outra pessoa por 15 min | quem sabe o e-mail de alguém consegue atrapalhar o login dessa pessoa | aceito: é o custo do limite por e-mail |
| 🟡 Fila do semáforo do argon2 sem tempo máximo | uma rajada longa deixa pedidos legítimos esperando sem resposta; não foi medido com a CPU de produção | junto com o limite externo |
| 🟡 Duas renovações ao mesmo tempo derrubam a sessão | a detecção de reuso não tem tolerância (D3): um app que renove em paralelo desloga o próprio usuário | regra do app: renovar uma vez por vez |
| 🟡 Sem "sair de todos os aparelhos" | quem perdeu o celular só fecha a sessão dele pelo próprio celular ou esperando os prazos; não há troca de senha que feche as outras sessões | junto com a troca de senha |
| 🟡 Versão web do app só em desenvolvimento | a lista `CORS_ORIGENS` de produção é vazia; o app no navegador só chama as rotas com token na máquina de desenvolvimento | depois do PR E do app, publicando a origem na lista |
| 🟡 Aprovação sem versão do orçamento | a tela aberta num aparelho aprova o conteúdo atual, mesmo que outro aparelho o tenha mudado | exige versão na API |
| 🟡 5 vulnerabilidades moderadas aceitas no npm | ferramentas de build e teste (`glob`, `minimatch`); ver "App Expo: CORS por origem" | rever a cada atualização do Expo |
| 🟡 Sem `Content-Security-Policy` nem `X-Frame-Options`; `/docs` público | uma política rígida quebraria a documentação interativa; o `/docs` mostra o mapa da API a qualquer pessoa (sem dados) | quando o `/docs` sair de produção ou ganhar política própria |
| 🟡 Sem limite de itens por orçamento | um orçamento com milhares de itens deixa a rota de alertas cara (negação de serviço por um usuário autenticado) | antes de ter usuários reais |
| 🟡 A API conecta ao banco com um usuário de permissão ampla | se houver uma injeção no futuro, o estrago não fica restrito às tabelas da aplicação | papel com permissão mínima, depois do marco |
| 🟡 429 fora do `/openapi.json` | 401, 404 e 409 estão documentados desde 16/12/2026; o 429 ainda não, e o fuzzing não confere se o código de status está documentado | documentar o 429 e ligar a checagem no fuzzing |
| 🟡 Sem limite de oficinas, veículos e orçamentos por conta | as listas são paginadas desde 17/12/2026, mas um usuário autenticado ainda pode criar milhares de linhas (carga no banco) | limite por conta, antes de ter usuários reais |
| 🟡 Paginação por deslocamento | um item que entra ou sai entre duas páginas faz a seguinte repetir ou pular um item; acima de 10 100 itens, o fim da lista não é alcançado | paginação por cursor, se as listas crescerem |
| 🟡 Mensagem do alerta repete o texto digitado | se uma tela futura mostrar a mensagem sem escapar, um `<script>` gravado na descrição roda no navegador (XSS armazenado). A API devolve JSON e não executa nada | regra para o front-end: nunca inserir a mensagem como HTML |
| 🟡 Contas falsas na comparação com a comunidade | com 4 contas, a mediana revela o valor exato que um 5º usuário pagou (sem nome, oficina nem data); com 5, o atacante define a referência de um carro sem usuários reais; acompanhar a mediana quando a contagem muda dá uma ideia aproximada do valor de quem entrou. O cadastro só é limitado por IP | só contam contas com mais de 30 dias (06/12/2026); arredondar a mediana segue em aberto |
| 🟡 Comparação sem índice | a marca e o modelo são normalizados na hora, em toda consulta; com muitos orçamentos a rota fica cara | coluna normalizada e índice quando o volume crescer |
| 🟡 Imagens base por tag | ver "Cadeia de suprimentos" | depois do marco |
| 🟡 `GET /categorias` aberto a qualquer origem | qualquer site ou script lê o catálogo e pode chamar a rota em volume (sem limite por IP nessa rota); o catálogo não tem dado pessoal | limite por IP na rota se o volume crescer |
| 🟡 Contas criadas por aplicativo de terceiros | o cadastro aceita pedido de qualquer site; contas criadas assim vão para produção (o primeiro cliente foi um trabalho acadêmico em Expo Snack); o dono da conta pode apagá-la (`DELETE /usuarios/me`), mas a conta abandonada fica | aceito; limpeza de contas paradas, se o volume crescer |

## Como reproduzir

**Testes automatizados** (o mesmo que o CI roda a cada push; o banco de testes é recriado do `schema.sql` + `seed.sql`):

```bash
pytest                   # tudo: 1255 testes, inclusive fuzzing e rajadas
pytest -m "not lento"    # pula corridas, rajadas e a medição de tempo do login
pytest -m "not fuzz"     # pula o Schemathesis e os testes de byte nulo
```

| Tema deste documento | Arquivo de teste |
|---|---|
| IDOR aninhado e lateral | `test_orcamentos.py`, `test_aprovacao.py`, `test_alertas_api.py`, `test_veiculos.py`, `test_manutencoes.py` |
| Oficinas privadas e listagens | `test_oficinas.py`, `test_orcamentos.py`, `test_veiculos.py`, `test_auth.py`, `test_seed.py` |
| Paginação das listagens | `test_paginacao.py` |
| Corrigir e apagar orçamento e item pendentes | `test_orcamento_edicao.py`, `test_aprovacao.py` |
| Manutenção sem orçamento | `test_manutencao_avulsa.py`, `test_exclusao_conta.py`, `test_migracoes.py` |
| Histórico de manutenções (posse, uma por orçamento, rajada) | `test_manutencoes.py`, `test_seed.py` |
| Entrada inválida | `test_fuzz.py`, `test_aprovacao.py` (red team) |
| Limite de tentativas e IP atrás de proxy | `test_limite.py` |
| Sessão: renovação com rotação e logout | `test_sessoes.py`, `test_auth.py`, `test_migracoes.py` |
| Exclusão da conta | `test_exclusao_conta.py` |
| Remoção da tabela `alertas` | `test_migracoes.py`, `test_exclusao_conta.py` |
| Cabeçalhos de segurança | `test_cabecalhos.py` |
| Catálogo público, login pelo navegador e CORS | `test_categorias.py` |
| App Expo: CORS por origem e sessão no aparelho | `test_cors_aplicativo.py`, `test_tipos_do_app.py`, `app/testes` (jest) |
| App Expo: telas de veículos e oficinas | `app/testes/veiculos.test.tsx`, `app/testes/hooks.test.tsx`, `app/testes/formularios.test.ts`, `test_tipos_do_app.py` |
| App Expo: orçamentos e alertas | `app/testes/orcamentos.test.tsx`, `app/testes/orcamentosFormulario.test.ts`, `test_tipos_do_app.py` |

**Mutações.** Para conferir que um teste protege uma defesa: remova a defesa no código (a seção correspondente diz qual trecho), rode o arquivo de teste, confira que ele falha e desfaça a mudança.

**Varredura (ZAP e sqlmap).** Os scripts que rodam as ferramentas **não estão no repositório**, de propósito:

- **Um kit de ataque pronto num repositório público** serve a qualquer pessoa, inclusive contra a URL de produção do próprio projeto.
- **Os scripts manipulam um token de acesso e o endereço de produção**, que não devem ficar versionados.
- **Ferramenta de ataque só roda contra alvo autorizado.** Quem for reproduzir deve usar o contêiner local, nunca um serviço de terceiros.

Para refazer a rodada pesada: suba o contêiner local (`docker compose up --build -d`); rode o ZAP pela imagem oficial, fixada por digest, contra o `/openapi.json` local; e rode o sqlmap no nível máximo (`--level=5 --risk=3`) contra `/veiculos/{id}` e `/veiculos/placa/{placa}`, usando o token de uma conta descartável. No fim, `docker compose down -v` apaga o banco junto com tudo o que a varredura criou.
