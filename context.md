# Context.md - Información para Futuras Iteraciones

**Proyecto:** GitLab Pipeline Analytics
**Última actualización:** 2026-05-19

---

## Propósito de este documento

Archivo de contexto rápido para nuevos developers o futuras sesiones.
Refleja el estado **real** del codebase (módulos que existen, modelos
declarados, decisiones aplicadas), no intenciones.

---

## Estado actual del proyecto

| Componente | Estado |
|---|---|
| Collector ETL (extract / transform / load) | Funcional, modo incremental |
| Database models (SQLAlchemy 2.0) | Completos, con índices y unique constraints |
| Dashboard Streamlit multipágina | Funcional |
| Docker Compose (postgres + collector + dashboard) | Listo |
| Logging estructurado JSON | `collector/logger.py` |
| Tests | pytest unit + integration |
| Parser Cucumber JSON nativo | `collector/cucumber_parser.py` (preferente) |
| Parser HTML Extent (fallback) | `collector/html_report_parser.py` |
| API REST | No implementada |
| Alertas | No implementadas |

### Versiones

Tomadas literal de `project/requirements.txt`:

| Paquete | Versión |
|---|---|
| Python | 3.12 (Dockerfile `python:3.12-slim`) |
| python-gitlab | 4.13.0 |
| SQLAlchemy | 2.0.36 |
| psycopg2-binary | 2.9.10 |
| pandas | 2.2.3 |
| streamlit | 1.40.2 |
| plotly | 5.24.1 |
| tenacity | 9.0.0 |
| beautifulsoup4 | 4.12.3 |
| lxml | 5.3.0 |
| pytest | 8.3.3 |
| ruff | 0.8.1 |

Ruff config (`project/pyproject.toml`): `line-length=140`, `target-version=py312`,
`select=["E","F","I","B","UP","SIM"]`, `ignore=["E501"]`.

PostgreSQL: `postgres:16-alpine` (ver `project/docker-compose.yml`).

---

## Estructura real del módulo `project/`

```
project/
├── Dockerfile                  # python:3.12-slim, CMD collector.scheduler
├── docker-compose.yml          # postgres + collector + dashboard
├── requirements.txt
├── pyproject.toml              # ruff
├── README.md
├── context.md                  # este archivo
├── schedule.md
├── sql/
│   └── init.sql                # bootstrap del schema (postgres-entrypoint)
├── logs/                       # collector.log (rotating file handler)
├── collector/
│   ├── __init__.py
│   ├── config.py               # Settings dataclass + get_settings()
│   ├── logger.py               # JsonFormatter, configure_logging()
│   ├── utils.py                # parse_datetime, normalize_status, truncate, safe_float, utcnow
│   ├── gitlab_client.py        # wrapper python-gitlab
│   ├── scheduler.py            # entrypoint: run_once() / main() con loop
│   ├── extractor.py            # GitLabExtractor → RawDataset
│   ├── transformer.py          # GitLabTransformer → TransformedDataset
│   ├── loader.py               # PostgresLoader (upserts ON CONFLICT)
│   ├── schedule_metrics.py     # detect_schedule_name, schedule_variables...
│   ├── cucumber_parser.py      # procesar_cucumber_json() — parser preferente
│   └── html_report_parser.py   # HtmlReportParser — fallback
├── database/
│   ├── __init__.py
│   ├── connection.py           # engine, session_scope(), ensure_runtime_schema()
│   ├── models.py               # SQLAlchemy DeclarativeBase
│   ├── seed.py
│   └── migrations/
│       ├── 001_initial.sql
│       ├── 002_schedule_executions.sql
│       └── 003_html_report_results.sql
├── dashboard/
│   ├── __init__.py
│   ├── app.py                  # entrypoint Streamlit + sidebar filtros
│   ├── pages/
│   │   ├── overview.py
│   │   ├── pipelines.py
│   │   ├── jobs.py
│   │   ├── analytics.py
│   │   ├── failures.py
│   │   ├── failing_tests.py
│   │   ├── history.py
│   │   ├── health_history.py
│   │   ├── comparisons.py
│   │   └── schedules.py
│   ├── services/
│   │   └── data_service.py     # get_filter_options, schedule_name_options, queries
│   ├── components/kpis.py
│   ├── charts/figures.py
│   └── styles/theme.py
└── tests/
    ├── unit/
    │   ├── test_transformer.py
    │   ├── test_schedule_metrics.py
    │   ├── test_schedule_transformer.py
    │   ├── test_persistence_policy.py
    │   ├── test_comparison_sql_contract.py
    │   ├── test_html_report_parser.py
    │   └── test_cucumber_parser.py
    └── integration/
        └── test_database_models.py
```

---

## Decisiones técnicas (estado actual del código)

### 1. Modelo incremental del collector

`scheduler.run_once()` toma `loader.latest_pipeline_update()` (= `MAX(Pipeline.updated_at_gitlab)`)
como cursor. Si no hay registros, usa `utcnow() - GITLAB_INITIAL_LOOKBACK_DAYS` (default 2 días).
`COLLECTOR_FORCE_FULL_SYNC=true` ignora el cursor y reextrae todo.

### 2. Upsert idempotente (Postgres `ON CONFLICT DO UPDATE`)

En `collector/loader.py::PostgresLoader._upsert(...)`. Usa
`sqlalchemy.dialects.postgresql.insert(...).on_conflict_do_update(index_elements=[...], set_={...})`.
Cada modelo declara la unicidad en `models.py` (`primary_key=True` o `UniqueConstraint(...)`).

### 3. Parser Cucumber JSON nativo (preferente)

**Archivo:** `collector/cucumber_parser.py` — función `procesar_cucumber_json(content)`.

Reglas BDD step-level implementadas:

- Solo se cuentan elementos con `type == "scenario"`. `background` se ignora.
- Un escenario es **failed** si ≥1 step tiene `result.status == "failed"`.
- Un escenario es **skipped** si no hay `failed` y ≥1 step está en
  `{"skipped","pending","undefined"}`.
- Un escenario es **passed** sólo si TODOS los steps tienen `status == "passed"`.
- Escenarios sin steps → tratados como `skipped` (no se ejecutó nada, no puede ser passed).

**Output principal:** `ParsedCucumberReport.counts == {"pass": X, "fail": Y, "skip": Z, "total": W}`.

**Tolerancia a errores:** payload vacío, JSON malformado, wrapper `{"features":[...]}` o
`{"data":[...]}`, falta de `elements`/`steps`/`result` — todos retornan ceros y log warning,
nunca levantan excepción (el ETL sigue corriendo).

### 4. Descarga de artefactos sólo para pipelines con schedule

En `collector/extractor.py::GitLabExtractor.extract()`:

- Antes de iterar pipelines, arma `pipeline_ids_with_schedule` a partir de
  `schedule_pipeline_links`.
- Para cada pipeline, si `pipeline_id` no está en ese set y `source != "schedule"`,
  saltea las descargas de reportes (log debug).
- Si está, intenta primero `_download_cucumber_report()` con paths candidatos
  (`target/cucumber-reports/cucumber.json`, `target/cucumber.json`,
  `target/cucumber-report/cucumber.json`).
- Si no hay cucumber.json, cae a `_download_html_report()` con
  `target/HtmlReport/index.html`.

Esto evita 404s en pipelines de push/MR que no producen reportes.

### 5. Preferencia cucumber > html en el transformer

`collector/transformer.py::_schedule_executions` consulta primero
`raw.cucumber_reports` y, si no hay match para el `pipeline_id`, cae a
`raw.html_reports`. Las dos ramas emiten métricas en el mismo shape
(`pass/fail/skip/total/execution_date/duration/report_hash/tests`) vía
`_metrics_from_cucumber` y `_metrics_from_html`.

### 6. Streamlit como UI

Multipágina por convención de `dashboard/pages/`. Filtros globales en `app.py`
guardados en `st.session_state` (`projects_filter`, `branches_filter`,
`statuses_filter`, `schedule_names_filter`, `date_from`, `date_to`). Las páginas
leen esos filtros y queryean vía `dashboard/services/data_service.py`.

### 7. SQLAlchemy 2.0 declarativo

`database/models.py` define `Base(DeclarativeBase)` y usa la sintaxis moderna
`Mapped[...]` + `mapped_column(...)`. Migrations manuales en
`database/migrations/NNN_*.sql`; **no se usa Alembic**.

### 8. `ensure_runtime_schema()` — patches idempotentes

`database/connection.py::ensure_runtime_schema()` corre tras `create_all` y
ejecuta `ALTER TABLE ... ADD COLUMN IF NOT EXISTS ...` + `CREATE INDEX IF NOT EXISTS`
para evolucionar el schema en bases viejas sin Alembic. Solo cubre
`schedules` y `schedule_executions`.

---

## Modelo de datos real (`database/models.py`)

Tablas declaradas en SQLAlchemy (`Base.metadata`):

| Tabla | Notas relevantes |
|---|---|
| `projects` | PK `id` (BigInteger), `path_with_namespace` unique |
| `schedules` | PK `id`, `gitlab_schedule_id` unique, `schedule_name`, `branch`, `cron` |
| `pipelines` | PK `id`, FK `project_id`, `status`, `duration`, `coverage`, `updated_at_gitlab` (cursor) |
| `jobs` | PK `id`, FK `pipeline_id`, `stage`, `status`, `trace_summary`, `failure_reason` |
| `stages` | UniqueConstraint `(project_id, pipeline_id, name)` |
| `metrics` | UniqueConstraint `(project_id, pipeline_id, scope_key, name)` |
| `artifacts` | UniqueConstraint `(job_id, filename, file_type)` |
| `failures` | `job_id` unique, `failure_reason`, `log_summary` |
| `executions` | Registro por corrida del ETL (started/finished/status/error_message) |
| `schedule_executions` | Pipeline ejecutado para un schedule. Counts: `pass_count`, `fail_count`, `skip_count` **y** alias legacy `passed_count`, `failed_count`, `skipped_count`, `total_tests`, `report_hash` |
| `test_results` | FK `execution_id` → `schedule_executions.id`. Un row por escenario |

> ⚠️ **Importante:** la tabla `pipelines` **NO** tiene columnas `tests_pass`,
> `tests_fail`, `tests_skip`, `estado_global`, `url_reporte_estatico`. Las
> métricas por escenario viven en `schedule_executions` y `test_results`. Si en
> el futuro se decide replicar agregados a `pipelines`, hay que agregar la
> migración + actualizar `models.py` + `loader.py`.

Índices compuestos definidos al final de `models.py`:

- `ix_pipelines_project_status_created`
- `ix_jobs_project_stage_status`
- `ix_schedule_executions_schedule_date`
- `ix_schedule_executions_name_date`
- `ix_test_results_execution_status`

---

## Variables de entorno

Definidas en `collector/config.py::Settings`. Valores con default:

| Variable | Default | Notas |
|---|---|---|
| `POSTGRES_HOST` | `postgres` | Hostname del servicio en docker-compose |
| `POSTGRES_PORT` | `5432` | |
| `POSTGRES_DB` | `gitlab_analytics` | |
| `POSTGRES_USER` | `gitlab` | |
| `POSTGRES_PASSWORD` | `gitlab` | |
| `GITLAB_URL` | `https://gitlab.com` | Cambiar a la URL self-hosted si aplica |
| `GITLAB_TOKEN` | `""` | **Requerido** — token con `read_api` |
| `GITLAB_PROJECT_IDS` | `""` | CSV de IDs o paths |
| `GITLAB_GROUP_IDS` | `""` | CSV de IDs de grupos |
| `COLLECTOR_INTERVAL_SECONDS` | `300` | Polling del scheduler |
| `COLLECTOR_FORCE_FULL_SYNC` | `false` | Ignora cursor incremental |
| `COLLECTOR_RUN_MODE` | `loop` | `once` para corrida única |
| `REQUEST_TIMEOUT_SECONDS` | `30` | |
| `GITLAB_PER_PAGE` | `100` | |
| `GITLAB_INITIAL_LOOKBACK_DAYS` | `2` | Para primera corrida sin cursor |
| `GITLAB_MAX_PIPELINES_PER_PROJECT` | `100` | |
| `LOG_LEVEL` | `INFO` | |
| `LOG_FILE` | `logs/collector.log` | RotatingFileHandler 10 MB × 5 |
| `STREAMLIT_PORT` | `8501` | Solo usado por docker-compose |

El scheduler salta la corrida y registra `Execution(status="skipped", ...)`
si falta `GITLAB_TOKEN` o si no hay `GITLAB_PROJECT_IDS`/`GITLAB_GROUP_IDS`.

---

## Limitaciones conocidas

### 1. Rate limit de GitLab

300 req/min por token. `GITLAB_MAX_PIPELINES_PER_PROJECT=100` y
`COLLECTOR_INTERVAL_SECONDS=300` mitigan; con muchos proyectos puede no alcanzar
en una corrida. Mitigación futura: GraphQL o webhooks.

### 2. Streamlit recarga full

`@st.cache_data` en `data_service` ayuda pero queries >100k filas se sienten.
Mitigación pendiente: pre-agregados en `metrics` o paginación front-end.

### 3. No hay soft-delete

Datos eliminados en GitLab permanecen en la BD. Crecimiento monotónico.

### 4. Collector single-process

No paralelo entre proyectos. Aceptable para <100 proyectos.

### 5. Falta de cucumber.json upstream

Si un job no fue configurado con `--plugin json:target/cucumber-reports/cucumber.json`,
el parser cae al HTML automáticamente. Para `miescuelatesting`, esto se agregó en
`pom.xml` (propiedad `cucumber.json.report`) y el path se archivó en
`.gitlab-ci.yml` (job `Test`, `artifacts.paths`).

---

## Gotchas comunes

### Conexión PostgreSQL

`could not translate host name "postgres"`: estás corriendo fuera del Docker
network. Usa `localhost` desde el host; `postgres` solo resuelve dentro de
compose.

### GITLAB_TOKEN sin permisos

`401 Unauthorized`: el token necesita scopes `api`, `read_api`, `read_repository`.

### `.env` no cargado

`docker compose` levanta `env_file: .env` en los servicios `collector` y
`dashboard`. Si modificás `.env` hay que `docker compose down && up --build`.

### Cucumber.json missing

Warning `No cucumber.json found for pipeline_id=XXXX`: el job no emitió el
artefacto. El extractor cae al HTML automáticamente. Para que el JSON exista
hay que tener el `--plugin json:target/cucumber-reports/cucumber.json` en las
opciones de Cucumber del runner (en este repo, en `pom.xml`).

---

## Cómo ejecutar

### Local (Docker)

```bash
cd project
cp .env.example .env    # editar GITLAB_TOKEN, IDs, password
docker compose up --build
# dashboard: http://localhost:8501
# postgres : localhost:5432 (gitlab / gitlab / gitlab_analytics)
```

### Corrida única del collector

```bash
COLLECTOR_RUN_MODE=once docker compose run --rm collector
```

### Tests

```bash
docker compose exec collector pytest -v
# o en host con venv activado:
pip install -r requirements.txt
pytest tests/unit -v
```

### Lint

```bash
ruff check .
```

### Consultas útiles directas

```bash
docker compose exec postgres psql -U gitlab -d gitlab_analytics
```

```sql
-- Última corrida del ETL
SELECT status, started_at, finished_at, pipelines_count, jobs_count
FROM executions ORDER BY started_at DESC LIMIT 5;

-- Métricas Cucumber por schedule (más recientes)
SELECT schedule_name, execution_date, pass_count, fail_count, skip_count, total_tests
FROM schedule_executions
ORDER BY execution_date DESC NULLS LAST LIMIT 10;

-- Tests fallidos del último mes
SELECT tr.test_name, tr.failed_step, tr.error_message, se.execution_date
FROM test_results tr
JOIN schedule_executions se ON se.id = tr.execution_id
WHERE tr.status = 'failed' AND se.execution_date > now() - interval '30 days'
ORDER BY se.execution_date DESC;
```

---

## Convenciones de código

### Estilo

- `from __future__ import annotations` al tope de cada módulo.
- Type hints (PEP 484). `Mapped[...]` / `mapped_column(...)` para SQLAlchemy 2.0.
- `dataclass(frozen=True)` para configuración inmutable (`Settings`).
- Logging via `logger = logging.getLogger(__name__)`. Formato JSON estructurado.
- `noqa: BLE001` permitido en bloques que tragan excepciones explícitamente
  (descargas de artefactos, parseos defensivos).

### Naming

- Funciones / variables: `snake_case`
- Clases: `PascalCase`
- Privadas: `_leading_underscore`
- Constantes: `UPPER_SNAKE_CASE`

### Imports

Orden: stdlib → third-party → local (`collector.`, `database.`, `dashboard.`).
Ruff `I` aplica el orden automáticamente.

---

## Puntos de entrada para tareas comunes

### Agregar página al dashboard

1. Crear `dashboard/pages/mi_pagina.py`.
2. Importar `streamlit as st` y `from dashboard.services.data_service import ...`.
3. Leer filtros globales desde `st.session_state.get("...")`.
4. Streamlit la detecta automáticamente.

### Agregar tabla a la BD

1. Definir modelo en `database/models.py` (PK, FKs, unique constraints, índices).
2. Crear `database/migrations/00X_descripcion.sql` con `CREATE TABLE IF NOT EXISTS`.
3. Si querés que se cree en bases ya existentes sin correr migrations a mano,
   agregar el statement a `database/connection.py::ensure_runtime_schema()`.
4. Actualizar `loader.py` con un `_upsert(MiModelo, data.mis_rows, ["id"])`.

### Agregar campo a `Pipeline`

Si en el futuro se quiere replicar `tests_pass/tests_fail/tests_skip/estado_global`
a la tabla `pipelines`:

1. `database/models.py::Pipeline`: agregar `Mapped[int] = mapped_column(...)`.
2. Migración SQL con `ALTER TABLE pipelines ADD COLUMN IF NOT EXISTS ...`.
3. `ensure_runtime_schema()`: replicar el ALTER.
4. `transformer.py::_pipeline()`: poblar los campos desde el report parseado
   (requiere que el transformer reciba acceso a `cucumber_reports`/`html_reports`,
   hoy sólo los usa `_schedule_executions`).
5. `loader.py`: el `_upsert(Pipeline, ...)` ya copia todas las columnas;
   verificar el `set_` del `on_conflict_do_update`.

### Agregar métrica DORA

1. Función en `collector/schedule_metrics.py` con firma
   `calculate_xxx(session: Session) -> float`.
2. Persistir en `metrics` (scope_key + name) o tabla nueva.
3. Renderizar en `dashboard/pages/analytics.py`.

---

## CI/CD (repo padre `miescuelatesting`)

El ETL **no corre en GitLab CI**; corre como daemon (`collector.scheduler` en
`docker compose`). Lo que sí corre en GitLab CI del repo padre es la suite
Java/Cucumber que produce los artefactos que este ETL consume.

Job `Test` de `.gitlab-ci.yml` (raíz del repo):

- Ejecuta `mvn clean test -Dcucumber.tags=$TAG`.
- Archiva `target/`, `target/HtmlReport/index.html` y
  `target/cucumber-reports/cucumber.json`.
- El `cucumber.json` se genera porque `pom.xml` agrega
  `--plugin json:target/cucumber-reports/cucumber.json` a
  `crowdar.cucumber.option` (propiedad `cucumber.json.report`).

---

## Recursos útiles

| Recurso | Link |
|---|---|
| GitLab API | https://docs.gitlab.com/ee/api/ |
| Cucumber JSON spec | https://github.com/cucumber/cucumber-json-schema |
| SQLAlchemy 2.0 | https://docs.sqlalchemy.org/en/20/ |
| Streamlit | https://docs.streamlit.io/ |
| Plotly | https://plotly.com/python/ |
| python-gitlab | https://python-gitlab.readthedocs.io/ |

---

## Próximas prioridades sugeridas

1. Persistir agregados de cucumber en `pipelines` (columnas `tests_pass`,
   `tests_fail`, `tests_skip`, `estado_global`) — hoy solo viven en
   `schedule_executions`.
2. Alertas Slack/Teams cuando `fail_count > 0` en schedules `health`/`smoke`.
3. Soft-delete o archiving por edad.
4. Cobertura de tests > 80% (hoy hay unit coverage parcial, integration mínima).
5. Endpoints REST si se necesita consumo programático fuera del dashboard.
