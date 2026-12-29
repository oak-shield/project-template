# project-template

> 🇺🇸 [Read in English](README.md)

Esqueleto de monólito modular: Python 3.13, uv, FastAPI + Typer, SQLAlchemy async (Postgres),
dependency-injector, Alembic, Google Cloud Storage e outbox transacional.
Ele vem com um harness para agentes de código: **guides** que orientam o agente antes de ele agir e
**sensors** que verificam o trabalho depois (veja [Harness engineering](#harness-engineering) abaixo,
`docs/architecture.md` e `docs/harness.md`).

## Harness engineering

Este repositório foi construído com base nas ideias do artigo
[Harness engineering for coding agent users](https://martinfowler.com/articles/harness-engineering.html)
(Birgitta Böckeler, martinfowler.com). No artigo, o *harness* é tudo o que fica em volta de um agente
de código, fora do modelo, e que direciona as mudanças dele para um bom codebase. Ele tem dois
objetivos: o agente acertar mais vezes já na primeira tentativa e corrigir os próprios erros antes
de uma pessoa revisar.

### Guides e sensors

| Conceito do artigo | Como foi aplicado aqui |
|---|---|
| **Guides** (feedforward): mostram ao agente o que é "bom" *antes* de ele agir | `CLAUDE.md` (comandos, estrutura, regras de ouro, definição de pronto; carregado em toda sessão), `docs/architecture.md` (cada regra e o motivo dela), as skills `new-module`, `new-use-case`, `new-migration`, `how-to-test` e `tdd` em `.claude/skills/`, o catálogo de regras inferenciais `docs/review-rules.md`, um diagrama de sequência por use case em `docs/use-cases/` e um hook lembrete de TDD (`.claude/hooks/tdd_reminder.py`) antes de cada edição em `src/` |
| **Ambient affordances**: um ambiente que o agente consegue ler e usar com facilidade | a mesma estrutura em todo módulo (`container.py`, `presentation/`, `application/`, `infra/`), `Result`/`Failure` em `src/types/`, ports como `Protocol` em `src/infra/**/ports/`, test doubles em `tests/fakes/`, approved fixtures e cassettes do vcrpy em `tests/fixtures/`, presenters e response models, e `src/modules/example` como referência funcionando |
| **Sensors** (feedback): verificam *depois* que o agente age e devolvem algo para ele corrigir | ruff, mypy strict, contratos do import-linter, regras de arquitetura em `tests/architecture`, testes unit/integration/e2e, o revert check (TDD-001..004: os testes alterados precisam falhar sem a mudança, camada por camada), o docs check (DOC-004), `alembic check`, ida e volta das migrações na CI, detecção de drift (vulture + deptry), testes de mutação (mutmut: as linhas alteradas em cada PR, MUT-001; tudo semanalmente), o integration guard (INT-001: o agente só faz commit e push de código em que os testes de integração passaram) e dois revisores inferenciais acionados por label no PR |
| Saída dos sensors **escrita para um LLM ler** | toda falha de arquitetura imprime `[ARCH-<ID>]` (ou `[TDD-<ID>]`, `[DOC-004]`) com um **Fix** (como corrigir) e um **Why** (por quê); os contratos do import-linter têm `broken_contract_guidance`. Cada id, regra e motivo fica num lugar só, o registro `harness/rules.py` |
| **Computacional vs inferencial** | a maioria dos sensors é computacional: determinísticos, rápidos e baratos. Regras que exigem julgamento são inferenciais: o catálogo `docs/review-rules.md` (`INF-*`) é verificado por um code reviewer (Claude) com a label `code-review` no PR, e os diagramas de sequência por um doc reviewer com a label `doc-review`. Uma revisão geral fora do catálogo ainda é uma **lacuna** (`/code-review` sob demanda) |
| **Keep quality left**: quanto mais barata a verificação, mais cedo ela roda | **edição**: hook PostToolUse `.claude/hooks/post_edit_ruff.py`. **turno**: Stop hook `.claude/hooks/stop_check.py` roda `make check`, e também `make test-integration` quando o docker está de pé, depois o revert check e o docs check. **commit**: `.pre-commit-config.yaml`. **PR**: CI `sensors: fast`, `sensors: integration` e `sensors: mutation of the changed lines`. **semanal**: CI `sensors: continuous` (drift + mutação + triagem do steering) |
| **Maintainability harness** | ruff, mypy strict, drift com vulture/deptry |
| **Architecture fitness harness** (fitness functions) | contratos do import-linter (`kernel-pure`, `infra-agnostic`, `modules-independent`, `module-layers`) e as regras ARCH-MOD/MODEL/REPO/UC/RES/PRES/ELT/CFG/TASK/TRANSPORT/TEST/DOC/RULE/STEER/OBS |
| **Behaviour harness** | testes unitários com fakes, testes de integração e e2e contra o Postgres real e o processo real da CLI, approved fixtures, o revert check (TDD inside-out, provado por camada) e testes de mutação para achar asserções que os testes não fazem |
| **Steering loop**: a pessoa melhora o harness | o registro `docs/steering.md` guarda os incidentes abertos (erros que escaparam do seu controle). Quando um se repete, o Stop hook faz o agente perguntar à pessoa: incluir um guide e/ou sensor, descartar ou adiar. Uma regra nova é registrada em `harness/rules.py` (o ARCH-RULE-001 confere que registro e sensors batem). Todo controle precisa estar listado em `docs/harness.md`, e o ARCH-DOC-001 falha se faltar algum |
| **Harnessability / harness templates** | este repositório *é* um harness template para um serviço CRUD modular: tipagem forte, fronteiras de módulo explícitas e uma única composition root (`src/appcontainer.py`) dão aos sensors algo firme para verificar |

### Pares guide ↔ sensor

Cada regra é ensinada por um guide e verificada por um sensor. Um guide sem sensor nunca é
verificado. Um sensor sem guide faz o agente repetir o mesmo erro. Alguns exemplos:

| Regra | Guide | Sensor |
|---|---|---|
| Módulos não importam uns aos outros (exceto `outbox.public`) | `CLAUDE.md`, `docs/architecture.md` | import-linter `modules-independent` |
| Um use case usa `@error_handler`, retorna `Result`, recebe as dependências por injeção e tem teste unitário | skill `new-use-case` | ARCH-UC-001..007 |
| Um módulo novo tem a estrutura padrão e está registrado no `AppContainer` | skill `new-module` | ARCH-MOD-001..003, `module-layers` |
| As migrações batem com os models e podem ser revertidas | skill `new-migration` | `alembic check`, ida e volta na CI |
| Mudança de comportamento vem com um teste que falha antes, camada por camada | skill `tdd`, hook `tdd_reminder.py` | revert check TDD-001..004 |
| Um módulo partner só extrai e carrega dados brutos, como foram entregues | `docs/architecture.md`, `docs/review-rules.md` | ARCH-ELT-001/002, INF-ELT-001/002 (code review por label) |

O mapa completo, com todos os controles, quando cada um roda e as lacunas conhecidas, está em
`docs/harness.md` (`make harness` imprime ele).

## Começando um projeto novo a partir deste template

1. Copie o repositório e renomeie: `name` no `pyproject.toml` (depois rode `uv lock`), os nomes de
   container e banco no `docker-compose.yml` e no `.github/workflows/ci.yml`, o `OTEL_SERVICE_NAME`
   (`src/config/settings.py`, `.env.example`), os nomes em `observability/` e em `scripts/grafana_dashboard.py`
   (depois `make dashboard`), e a primeira linha do `CLAUDE.md`.
2. `cp .env.example .env` (e `.env.test` para integration/e2e) e preencha os valores.
3. `uv sync && docker compose up -d && make migrate && make check`.
4. Crie seus módulos com a skill `new-module` e os use cases com `new-use-case`.
5. Quando não precisar mais dele, apague `src/modules/example` (junto com os testes dele e `tests/e2e/modules/outbox`, que o usa, as entradas em
   `src/appcontainer.py` (o provider e o pacote em `wiring_config`), `src/main_cli.py`,
   `src/main_api.py`, o contrato `module-layers`, `[tool.mutmut]` no `pyproject.toml` e
   `docs/use-cases/example/`), rode `make docs` e gere uma migração que remova `example_note`.

## O módulo de exemplo

`src/modules/example` mostra todas as camadas de ponta a ponta:

```bash
uv run python -m src.main_cli example create-note --title "hello"   # command da CLI (escrita, UoW)
uv run fastapi dev                                                  # GET /example/notes (réplica de leitura)
```

**Demonstração do outbox.** O `CreateNote` também enfileira a task `note_created`
(`src/modules/example/application/tasks/note_created.py`) via `TaskOutboxRepository`, na mesma transação
da nota. A linha da task em `outbox_task_outbox` só existe se a nota foi commitada, e só é
entregue ao dispatcher depois do commit:

```bash
docker compose exec postgres psql -U username -d project_template \
  -c "select task_name, payload, processed_at from outbox_task_outbox"
```

Por enquanto o dispatcher (`src/modules/outbox/infra/transport/queue/dispatcher.py`) só faz log:
publicar numa fila de verdade fica para cada projeto. O worker executa as tasks pendentes a partir da tabela:

```bash
uv run python -m src.main_cli outbox run   # uma vez; --watch continua drenando
```

## Observabilidade

Cada comando da CLI, request HTTP e task do outbox é um *flow* com um end2end id (`--end2end-id`,
header `X-End2End-Id`), presente em toda linha de log e span, e o tempo dele é dividido em db, http,
storage, queue e code. Para ver no Grafana (`http://localhost:3000`, dashboard "Flows"):

```bash
docker compose up -d otel-lgtm   # depois defina OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318
```

Detalhes: [docs/architecture.md](docs/architecture.md#observability).

## Comandos

```bash
make check              # lint + mypy + arquitetura + testes unitários (sem banco)
make test-integration   # integration + e2e (precisa do docker compose)
make migration name=".." / make migrate
make mutation-diff      # mutantes das linhas alteradas que os testes unitários não pegam
make steering           # incidentes abertos do harness (docs/steering.md)
make harness            # mapa de guides e sensors
make docs               # regenera os diagramas ER, o índice do README e a tabela de regras
```

## Documentação

- [Arquitetura](docs/architecture.md): camadas, regras de dependência e o motivo de cada regra.
- [Harness](docs/harness.md): os guides e sensors que mantêm o código em forma.
- [Regras de revisão inferencial](docs/review-rules.md): as regras que só julgamento verifica.
- Por módulo: o modelo de dados (gerado dos models) e um diagrama de sequência por use case
  (escrito à mão, mantido em dia pelo ARCH-DOC-002 e pelo DOC-004). O índice está no
  [README em inglês](README.md#modules) (gerado pelo `make docs`).
