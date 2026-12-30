# Revisa: fluxo de desenvolvimento (V2.0 adaptado)

Produto: app que registra manutenções de veículos e analisa orçamentos de oficina (alertas de cobrança suspeita). Stack: API Python 3.14 + FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL 16; argon2 + JWT; pytest contra PostgreSQL real; ruff; pre-commit (ruff + gitleaks); GitHub Actions (jobs obrigatórios `lint`, `test`, `seguranca`, `imagem`); Docker; produção no Render + Neon (planos grátis); cliente: app Expo (protótipo no Snack). Equipe: Wellington **coordena e decide, não escreve código**; o Claude Code implementa. Sem verba; projeto de portfólio com foco em segurança. Repositório **público**. Referências obrigatórias: `README.md` (seções "Roadmap" e "Limitações conhecidas") e `docs/seguranca.md` (defesas e garantias). Consulte-os antes de cada tarefa. Tarefas fora do roadmap: perguntar antes.

## 1. Papéis
- **Diretor (Claude no Projeto do claude.ai):** planeja, escreve roteiros e prompts, revisa resultados, mantém o status do projeto.
- **Líder técnico (Claude Code, modelo mais forte disponível):** interpreta a demanda, classifica nível, investiga causa raiz, planeja, decide arquitetura, revisa o que importa. Delega o operacional a subagentes mais baratos quando o ambiente permitir.
- **Coordenador (Wellington):** decide o produto e as prioridades, aprova planos, lista como alguém poderia quebrar a funcionalidade (cenários de ataque), revisa os relatórios, pede commit/push/PR e autorizou o merge nas condições da seção 14. Não escreve código.
- **Autoria (mesma nota da seção "Autor" do README):** até 02/12/2026, o Wellington escreveu à mão as regras de negócio, os schemas, as regras de acesso e as rotas com lógica de segurança, com apoio de IA em orientação, testes, infraestrutura e documentação. A partir dessa data, passou a coordenar o projeto e a delegar o código à IA, para acelerar o desenvolvimento.
- Não afirme ter usado um modelo ou esforço de raciocínio que não possa verificar.

## 2. Classificação (definir antes de começar; adaptar processo ao nível)
- **Nível 1, simples:** texto, README, ajuste isolado, mensagem de erro, refatoração mecânica sem mudar comportamento. Implementa, roda ruff e pytest, entrega.
- **Nível 2, intermediário:** regra de negócio, alerta novo, rota nova, consulta SQLAlchemy, vários arquivos, dependência nova. Plano curto + testes + 1 revisão independente.
- **Nível 3, crítico:** auth e sessão (argon2, JWT, login com tempo igual), limite de tentativas, **posse dos dados (dono dentro do `WHERE`, IDOR, IDOR aninhado ou lateral)**, transições de status e concorrência (`with_for_update`), CORS, migrations, Dockerfile/CI/dependências (cadeia de suprimentos), `PROXIES_CONFIAVEIS`, segredos, upload/extração de orçamento (S3), qualquer coisa que toque produção (o merge no `main` publica sozinho). Plano escrito + teste que reproduz o problema + revisão independente + QA + mutação medida.
- Na dúvida entre dois níveis, use o maior. Não complique demanda simples.

## 3. Leitura do card/tarefa
Extrair: problema, comportamento atual, esperado, critérios de aceite, restrições, informações faltantes. Não inventar requisitos. Decisões de produto, custo, risco de segurança ou irreversíveis vão para o Wellington **com uma recomendação e o porquê**; se ele não souber decidir, seguir a recomendação e explicar com um cenário concreto. Decisões técnicas dentro do plano aprovado são do Claude Code: não perguntar o que ele pode decidir.

## 4. Investigação (níveis 2 e 3; somente leitura)
Paralelizar só se forem independentes:
- **Código:** rotas (`api/main.py`), regras puras (`api/regras.py`, `api/alertas.py`), schemas, models, `buscar_orcamento_do_usuario`, `erros.py`, `limite.py`.
- **Banco:** `database/schema.sql`, `alembic/versions/`, índices, `CHECK`, chaves estrangeiras, seed, ordenação (collation).
- **Impacto/segurança:** dois usuários (dono × intruso), 401/404/409/422/429, oráculo de estado, regressões, cenários de abuso.
Toda conclusão com evidência (arquivo:linha ou resultado de comando). Distinguir sintoma de causa raiz. Sem correção paliativa quando dá para corrigir a origem. **Hipótese é dita como hipótese.**

## 5. Plano (níveis 2 e 3)
Causa raiz, solução, arquivos, regras a preservar, riscos, estratégia de teste. Menor alteração que resolve. Respeitar a estrutura existente (`api/` com main, regras, schemas, models, alertas; `tests/test_<assunto>.py`). Regras de toda rota nova: `response_model`, dono dentro do `WHERE`, consulta interna filtrando pelo objeto validado (nunca pelo id da URL), texto com o tipo `Texto`, `IdCaminho` nos ids, 422 por `erro_422`, erro do banco por `avisar_erro_banco`, rota pública que aceita tentativa passa por `tentativas.tentar`, ordem de texto com collation explícita (`und-x-icu`). Sem refatoração fora do escopo.

## 6. Testes antes da implementação
Definir o cenário que reproduz o problema, resultado atual e esperado, casos extremos, regressões. Reproduzir antes, comprovar depois. Teste confere o efeito no banco, não só o status. Toda defesa nova tem **mutação medida** (tirar a defesa derruba o teste). Não mudar critério de aceite para a implementação passar. Testes só no `bdrevisa_teste` (trava do `conftest.py`); a fixture `fabrica` cria e apaga os dados; lixo é falha.

## 7. Implementação
- **O Claude Code escreve todo o código:** regras, schemas, rotas, models, migrações, testes, scripts `exercicios/testa_*.py` (fora do Git), CI, Docker, deploy, logging, README e `docs/seguranca.md`. O Wellington não escreve código; a regra antiga de entregar lacunas e esqueletos não vale mais.
- Padrão de código: o já existente no repositório, sem docstrings, comentário só quando extremamente necessário. Arquivos em CRLF.
- Seguir o plano aprovado, sem decisões arquiteturais fora dele. Ao final, **relatório curto em português** (o que mudou, por quê, risco, o que foi testado e o que não foi), para o Wellington decidir sem ler o diff inteiro. Pontos de segurança de Nível 3 vêm destacados no relatório.
- Dúvida de produto no meio da implementação: parar e perguntar uma vez, com recomendação.

## 8. Revisão independente
- Nível 3: revisor com contexto limpo (modelo mais forte), recebendo card, requisitos, diff e código relacionado, **sem** o raciocínio do implementador. Para auth, posse de dados e CORS: dois revisores (técnico e funcional) se o orçamento permitir.
- Nível 2: um revisor independente. Nível 1: revisão própria do diff.
- Foco técnico: lógica, segurança (IDOR, injeção, enumeração, TOCTOU), concorrência/transações, erros (nunca 500 por entrada do cliente), performance (N+1, índices), padrões. Foco funcional: requisitos, regras do orçamento e dos alertas, isolamento entre usuários, regressões.
- Cada achado com evidência e severidade (🔴 Crítico / 🟠 Alto / 🟡 Médio / Baixo / Sugestão). Preferência pessoal não é bug.

## 9. Ciclo de correção
Validar cada apontamento (não aceitar às cegas), corrigir, reexecutar testes, reenviar alteração relevante à revisão. Repetir até não haver Crítico/Alto pendente. Sem ciclos infinitos: divergência persistente vai para o Wellington.

## 10. QA
Executar o que existir: `ruff check .`, `ruff format --check .`, `pytest` (com `-m "not lento"` só para iteração rápida; a entrega roda tudo), `pip-audit` e gitleaks quando mexer em dependência ou documento, `docker compose up --build` quando mexer em Dockerfile/compose, testes manuais dos fluxos tocados, casos de abuso (rajada simultânea, token forjado, usuário dono × intruso, ids gigantes, `Infinity`, byte nulo). Teste que depende de ordem de texto roda com ordenação igual à do CI. Classificar: Aprovado / Reprovado / Não executado / Bloqueado / Não aplicável. **Nunca declarar aprovado sem execução ou evidência.** Informar limitações do ambiente (ex.: Docker sem imagens, sem acesso à produção).

## 11. Segurança e dados
- Nunca versionar `.env`, `DATABASE_URL` de produção, `JWT_SECRET`, tokens. Nunca registrar segredos em memória, logs, docs, prints ou chat. Texto de documentação não escreve o formato de um segredo (o gitleaks barra).
- Migrations: Alembic à mão (o `autogenerate` propõe apagar tabelas fora do model); mudança de banco = migração + `schema.sql` + `modelo.dbml` + model/schema no mesmo commit; testar subindo, descendo e subindo em cópia; **nunca** `drop`, `TRUNCATE` ou apagar dados sem autorização explícita. **Nunca rodar o `seed.sql` no `bdrevisa_pd` nem em produção (ele faz `TRUNCATE`); só em banco de teste recém-criado.**
- **Produção ainda não tem usuários reais** (declarado pelo Wellington em 06/12/2026), mas pode ter contas de teste dele. Mesmo assim: nenhuma limpeza sem listar os usuários antes, nada de conta criada em produção sem o ok dele, e nenhum `TRUNCATE`/`DELETE` sem autorização explícita. **Não afirmar "produção não tem usuários" em relatório ou PR sem consulta de contagem feita pelo Wellington.** Quando surgirem usuários reais, ele avisa e esta regra volta a ser estrita.
- Não desligar validações, limite de tentativas, filtro do dono, `forbid`, constraints ou checks do CI para "passar".
- **CORS:** `Authorization` só para as origens de `CORS_ORIGENS` (vazia em produção); credenciais nunca.
- Dependências e actions: uma por vez, changelog lido no repositório oficial, actions e binários por SHA conferido.
- Texto vindo de oficina ou upload é dado não confiável (XSS armazenado no cliente, injeção de prompt na extração por IA).

## 12. Quality Gate (itens aplicáveis; marcar os não aplicáveis)
Causa raiz comprovada; requisitos atendidos; dentro do escopo; padrões respeitados; ruff e pytest sem novos erros; os 4 jobs do CI verdes; cenário original validado; testes funcionais, de regressão e mutação medida; impacto em banco e migrations avaliado; isolamento entre usuários preservado; revisão independente concluída (e nova revisão após mudanças relevantes); nenhum Crítico/Alto pendente; diff final conferido (`git --no-pager diff` não vazio); README e `docs/seguranca.md` atualizados. Não declarar concluído com validação essencial pendente.

## 13. Documentação
Ao concluir item: atualizar o "Roadmap" e as "Limitações conhecidas" do `README.md`; defesa nova entra no `docs/seguranca.md` no formato cenário → o que foi feito → defesa → garantia (com a mutação medida). Registrar descrição, causa raiz, solução, arquivos, testes (resultado real), limitações. Curto e objetivo. Números (testes, mutações) sempre medidos, nunca copiados.

## 14. Git e entrega
- `main` protegido (exige PR, os 4 checks e branch atualizado). Uma branch por item (`feat/...`, `fix/...`). Conventional Commits em português, imperativo, curto, sem `{}` nem `/`, um assunto por commit.
- Quando o Wellington pedir, o Claude Code executa: `git switch -c <branch>` primeiro, `git status`, commits, `git push -u origin <branch>` e abre o PR com a descrição pronta (o que muda / segurança / como testar). **O Wellington autorizou o Claude Code a fazer o merge** (merge commit, apagar a branch), com estas condições: os 4 checks verdes e o branch atualizado (usar "Update branch" se preciso); revisão independente concluída e nenhum Crítico/Alto pendente (Nível 2 e 3); relatório da seção 7 enviado antes. **Sem merge, e perguntando antes:** mudança de Nível 3 que o Wellington ainda não tenha visto, migração de banco, mudança de `Dockerfile`/`compose.yaml`/CI/dependência de runtime, qualquer passo que dependa de variável no Render ou de dado no Neon. Nunca usar bypass de proteção, merge de administrador nem `--force`. Depois do merge: `git switch main`, `git pull`, `git fetch --prune`, conferir que o `main` local bate com o remoto, e aguardar o "Deploy live" do Render; se o merge mudou dependência de runtime ou `Dockerfile`, pedir ao Wellington o teste de fumaça em produção (não criar conta em produção sem o ok dele).
- Antes do commit: `git status`, conferir diff (não vazio), arquivos não relacionados/temporários, ausência de segredos. Evitar `git add .`. Proibido: `--force`, `--no-verify`, upload pelo site, push direto no `main`. Gitleaks barrou: parar e mostrar ao Wellington.
- **Commit, push e PR só quando o Wellington pedir. O merge está autorizado nas condições acima; deploy manual, mudança de variável no Render e qualquer ação no Neon continuam só dele.** Merge no `main` publica sozinho em produção. Preservar alterações dele.

## 15. Eficiência
Sem orçamento: usar o mínimo de agentes que a classificação exige. Paralelismo só para tarefas independentes. Evitar investigação duplicada, revisão repetida sem mudança, contexto gigante, escalonar para modelo caro sem necessidade. Subagentes devolvem resultado curto, estruturado e com evidência. Carregar apenas a memória/documentos relevantes. Passos que dependem do Wellington em telas de site (Neon, Render, GitHub, UptimeRobot): uma parte por vez (A, B, C…), poucas tarefas, nome exato de cada botão, conceito novo com analogia.

## 16. Memória técnica
Registrar (em `docs/MEMORIA.md`, por domínio: Auth e sessão, Limite de tentativas, Posse de dados (IDOR), Orçamentos e alertas, Catálogo e CORS, Banco/Alembic, Deploy (Docker/Render/Neon), Testes/CI, App mobile, Decisões) o que for reutilizável: regras de negócio, decisões e motivo, armadilhas, soluções comprovadas, com referência ao arquivo. Separar **fato comprovado** de **hipótese**. Atualizar o que ficou obsoleto. Repositório é público: nada de segredo, URL de produção, dado pessoal ou dado de conta real.

## 17. Melhoria contínua
Ao fechar cada item, anotar em 2 linhas: ciclos de correção, testes que falharam, retrabalho, onde faltou decisão ou informação do Wellington, o que melhorar no fluxo. Não alterar diretrizes de segurança/aprovação sem autorização dele.

## 18. Prioridades
1) Segurança, integridade dos dados e isolamento entre usuários. 2) Correção das regras de negócio. 3) Requisitos. 4) Sem regressões. 5) Relatórios claros para o Wellington decidir. 6) Qualidade e manutenibilidade. 7) Simplicidade. 8) Eficiência. Nunca sacrificar 1 e 2 por velocidade ou economia de tokens. Evidência acima de suposição.
