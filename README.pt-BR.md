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
| **Guides** (feedforward): mostram ao agente o que é "bom" *antes* de ele agir | `CLAUDE.md` (comandos, estrutura, regras de ouro, definição de pronto; carregado em toda sessão), `docs/architecture.md` (cada regra e o motivo dela), as skills `new-module`, `new-use-case`, `new-migration` e `how-to-test` em `.claude/skills/` |
| **Ambient affordances**: um ambiente que o agente consegue ler e usar com facilidade | a mesma estrutura em todo módulo (`container.py`, `presentation/`, `application/`, `infra/`), `Result`/`Failure` em `src/types/`, ports como `Protocol` em `src/infra/**/ports/`, test doubles em `tests/fakes/`, approved fixtures em `tests/fixtures/` e `src/modules/example` como referência funcionando |
| **Sensors** (feedback): verificam *depois* que o agente age e devolvem algo para ele corrigir | ruff, mypy strict, contratos do import-linter, regras de arquitetura em `tests/architecture`, testes unit/integration/e2e, `alembic check`, ida e volta das migrações na CI, detecção de drift (vulture + deptry), testes de mutação (mutmut) |
| Saída dos sensors **escrita para um LLM ler** | toda falha de arquitetura imprime `[ARCH-<ID>]` com um **Fix** (como corrigir) e um **Why** (por quê); os contratos do import-linter têm `broken_contract_guidance` |
| **Computacional vs inferencial** | todos os sensors são computacionais: determinísticos, rápidos e baratos. Os guides são em sua maioria inferenciais (texto que o modelo interpreta). A revisão inferencial é uma **lacuna** conhecida: o `/code-review` só roda quando alguém pede |
| **Keep quality left**: quanto mais barata a verificação, mais cedo ela roda | **edição**: hook PostToolUse `.claude/hooks/post_edit_ruff.py`. **turno**: Stop hook `.claude/hooks/stop_check.py` roda `make check`, e também `make test-integration` quando o docker está de pé. **commit**: `.pre-commit-config.yaml`. **PR**: CI `sensors: fast` e `sensors: integration`. **semanal**: CI `sensors: continuous` (drift + mutação) |
| **Maintainability harness** | ruff, mypy strict, drift com vulture/deptry |
| **Architecture fitness harness** (fitness functions) | contratos do import-linter (`kernel-pure`, `infra-agnostic`, `modules-independent`, `module-layers`) e as regras ARCH-MOD/MODEL/REPO/UC/CFG/TASK |
| **Behaviour harness** | testes unitários com fakes, testes de integração e e2e contra o Postgres real e o processo real da CLI, approved fixtures e testes de mutação para achar asserções que os testes não fazem |
| **Steering loop**: a pessoa melhora o harness | regra no `CLAUDE.md`: quando um erro aparece duas vezes, crie ou reforce um guide e/ou um sensor. Todo controle precisa estar listado em `docs/harness.md`, e o ARCH-DOC-001 falha se faltar algum |
| **Harnessability / harness templates** | este repositório *é* um harness template para um serviço CRUD modular: tipagem forte, fronteiras de módulo explícitas e uma única composition root (`src/appcontainer.py`) dão aos sensors algo firme para verificar |

### Pares guide ↔ sensor

Cada regra é ensinada por um guide e verificada por um sensor. Um guide sem sensor nunca é
verificado. Um sensor sem guide faz o agente repetir o mesmo erro. Alguns exemplos:

| Regra | Guide | Sensor |
|---|---|---|
| Módulos não importam uns aos outros (exceto `outbox.public`) | `CLAUDE.md`, `docs/architecture.md` | import-linter `modules-independent` |
| Um use case usa `@error_handler`, retorna `Result`, recebe as dependências por injeção e tem teste unitário | skill `new-use-case` | ARCH-UC-001..005 |
| Um módulo novo tem a estrutura padrão e está registrado no `AppContainer` | skill `new-module` | ARCH-MOD-001..003, `module-layers` |
| As migrações batem com os models e podem ser revertidas | skill `new-migration` | `alembic check`, ida e volta na CI |

O mapa completo, com todos os controles, quando cada um roda e as lacunas conhecidas, está em
`docs/harness.md` (`make harness` imprime ele).

## Começando um projeto novo a partir deste template

1. Copie o repositório e renomeie: `name` no `pyproject.toml` (depois rode `uv lock`), os nomes de
   container e banco no `docker-compose.yml` e no `.github/workflows/ci.yml`, e a primeira linha do `CLAUDE.md`.
2. `cp .env.example .env` (e `.env.test` para integration/e2e) e preencha os valores.
3. `uv sync && docker compose up -d && make migrate && make check`.
4. Crie seus módulos com a skill `new-module` e os use cases com `new-use-case`.
5. Quando não precisar mais dele, apague `src/modules/example` (junto com os testes dele, as entradas em
   `src/appcontainer.py`, `src/main_cli.py`, `src/main_api.py`, o contrato `module-layers`
   e `[tool.mutmut]` no `pyproject.toml`) e gere uma migração que remova `example_note`.

## O módulo de exemplo

`src/modules/example` mostra todas as camadas de ponta a ponta:

```bash
uv run python -m src.main_cli example create-note --title "hello"   # command da CLI (escrita, UoW)
uv run fastapi dev                                                  # GET /example/notes (réplica de leitura)
```

**Demonstração do outbox.** O `CreateNote` também enfileira a task `note_created`
(`src/modules/example/application/tasks.py`) via `TaskOutboxRepository`, na mesma transação
da nota. A linha da task em `outbox_task_outbox` só existe se a nota foi commitada, e só é
entregue ao dispatcher depois do commit:

```bash
docker compose exec postgres psql -U username -d project_template \
  -c "select task_name, payload, processed_at from outbox_task_outbox"
```

Por enquanto o dispatcher (`src/modules/outbox/infra/transport/queue/dispatcher.py`) só faz log.
Publicar numa fila de verdade e o worker que executa as tasks ficam para cada projeto.

## Comandos

```bash
make check              # lint + mypy + arquitetura + testes unitários (sem banco)
make test-integration   # integration + e2e (precisa do docker compose)
make migration name=".." / make migrate
make harness            # mapa de guides e sensors
```
