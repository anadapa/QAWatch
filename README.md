# GitLab Pipeline Analytics

Plataforma Python 3.12 para recolectar GitLab Scheduled Pipelines, pipelines, jobs, artifacts, fallas y métricas DORA, persistirlas en PostgreSQL y visualizarlas en Streamlit.

## Arquitectura

- `collector`: ETL incremental con `python-gitlab`, pandas, retries, paginación, logging estructurado y upserts.
- `database`: modelos SQLAlchemy declarativos, relaciones, constraints e índices.
- `dashboard`: Streamlit + Plotly con filtros globales, KPIs, pipelines, jobs, analytics y fallas.
- `sql`: bootstrap SQL para PostgreSQL.
- `tests`: base para unit e integration tests con pytest.

## Ejecución local

```bash
cp .env.example .env
docker compose up --build
```

Dashboard: `http://localhost:8501`

## Configuración

Variables principales:

- `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`
- `GITLAB_URL`
- `GITLAB_TOKEN`
- `GITLAB_PROJECT_IDS`: ids o paths separados por coma
- `GITLAB_GROUP_IDS`: grupos separados por coma, incluye subgrupos
- `STREAMLIT_PORT`
- `COLLECTOR_INTERVAL_SECONDS`
- `GITLAB_INITIAL_LOOKBACK_DAYS`: ventana inicial cuando la base está vacía.
- `GITLAB_MAX_PIPELINES_PER_PROJECT`: límite de pipelines por proyecto en cada corrida.

El token de GitLab debe tener permisos de lectura de API sobre los proyectos o grupos configurados.

## ETL

El collector obtiene el máximo `updated_at_gitlab` persistido y lo usa como cursor incremental. Cada ejecución registra estado en `executions` y persiste con upserts para evitar duplicados.

Modo una sola corrida:

```bash
COLLECTOR_RUN_MODE=once docker compose up --build collector
```

## Dashboard

Páginas:

- Overview: total pipelines, success rate, failed jobs, duración promedio, coverage y tendencia semanal.
- Pipelines: tabla filtrable, estado, duración por proyecto y evolución temporal.
- Jobs: jobs lentos, fallidos, tiempos por stage y heatmap.
- Analytics: DORA, MTTR, deployment frequency, lead time y change failure rate.
- Failures: errores frecuentes, pipelines fallidos y logs resumidos.

## Base de datos

Tablas:

- `projects`
- `schedules`
- `pipelines`
- `jobs`
- `stages`
- `metrics`
- `artifacts`
- `failures`
- `executions`

El SQL inicial está en `sql/init.sql`; los modelos fuente están en `database/models.py`.

## Tests

```bash
pip install -r requirements.txt
pytest
```

## Troubleshooting

- `GITLAB_TOKEN is required`: definir token válido en `.env`.
- Dashboard sin datos: validar `GITLAB_PROJECT_IDS` o `GITLAB_GROUP_IDS` y revisar `logs/collector.log`.
- Error de conexión PostgreSQL: confirmar healthcheck y credenciales del `.env`.
- Rate limit GitLab: aumentar `COLLECTOR_INTERVAL_SECONDS` o reducir cantidad de proyectos.

## Screenshots

Colocar capturas en `docs/screenshots/overview.png`, `pipelines.png`, `analytics.png` y `failures.png`.
