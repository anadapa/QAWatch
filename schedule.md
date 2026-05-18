# GitLab Pipeline Analytics - Documentación Completa

**Fecha:** May 18, 2026  
**Versión:** Python 3.12  
**Stack:** Streamlit + SQLAlchemy + PostgreSQL + python-gitlab

---

## 📋 Resumen Ejecutivo

Plataforma ETL de código abierto para recopilar, procesar y visualizar pipelines, jobs, artefactos y métricas DORA desde GitLab. Sistema incremental con persistencia en PostgreSQL y dashboard interactivo en Streamlit.

**Propósito:** Observabilidad histórica y operacional de pipelines, CI/CD metrics y análisis de fallos.

---

## 🏗️ Arquitectura del Proyecto

### Componentes Principales

```
project/
├── collector/          # ETL incremental (extracción de GitLab)
├── database/           # Modelos SQLAlchemy + migraciones
├── dashboard/          # Interface Streamlit + visualizaciones
├── sql/                # Scripts iniciales PostgreSQL
├── tests/              # Casos de prueba (unit + integration)
├── logs/               # Bitácoras de ejecución
└── docker-compose.yml  # Orquestación de servicios
```

### Stack Tecnológico

| Capa          | Tecnología           | Versión   | Propósito                          |
|---------------|----------------------|-----------|----------------------------------------|
| Backend       | Python               | 3.12      | Ejecución de lógica ETL               |
| API           | python-gitlab        | 4.13.0    | Comunicación con GitLab               |
| Database      | PostgreSQL           | Latest    | Persistencia de datos                 |
| ORM           | SQLAlchemy           | 2.0.36    | Modelos relacionales                  |
| Frontend      | Streamlit            | 1.40.2    | Dashboard interactivo                 |
| Visualización | Plotly               | 5.24.1    | Gráficos dinámicos                    |
| Contenedor    | Docker Compose       | -         | Orquestación local/prod               |
| Testing       | pytest               | 8.3.3     | Framework de pruebas                  |

---

## 📊 Modelo de Datos

### Tablas Principales

#### `projects`
Almacena información base de proyectos de GitLab.

```sql
- id (BigInteger, PK)
- name (String)
- path_with_namespace (String, UNIQUE)
- web_url (String)
- default_branch (String)
- visibility (String)
- created_at_db, updated_at_db
```

#### `schedules`
Pipelines programados mediante cron en GitLab.

```sql
- id (BigInteger, PK)
- gitlab_schedule_id (BigInteger, UNIQUE)
- schedule_name (String)
- project_id (FK → projects.id)
- cron, cron_timezone
- active (Boolean)
- next_run_at (DateTime)
- owner_username (String)
```

#### `pipelines`
Historial completo de ejecuciones de pipeline.

```sql
- id (BigInteger, PK)
- project_id (FK → projects.id)
- iid, sha, ref, source
- status (success, failed, running, etc)
- created_at, started_at, finished_at, updated_at_gitlab
- duration, coverage
- user_username
- web_url
```

#### `jobs`
Jobs individuales dentro de pipelines.

```sql
- id (BigInteger, PK)
- pipeline_id (FK → pipelines.id)
- project_id (FK → projects.id)
- name, stage, status
- allow_failure, created_at, started_at, finished_at
- duration, queued_duration, coverage
- trace_summary, failure_reason
- runner_description, user_username
```

#### `stages`
Agrupación de jobs por etapas.

```sql
- id (BigInteger, PK, autoincrement)
- pipeline_id (FK → pipelines.id)
- project_id (FK → projects.id)
- name, status, duration
```

#### `metrics` (opcional)
Métricas DORA y KPIs adicionales.

#### `artifacts` (opcional)
Información de artefactos generados por jobs.

#### `failures` (opcional)
Análisis y categorización de fallos.

#### `executions`
Control de ejecuciones del collector (timestamps, registros).

---

## 🔄 Flujo ETL (Collector)

### Modo de Operación

```
1. INICIALIZACION
   ├─ Cargar configuración (.env)
   ├─ Conectar PostgreSQL
   └─ Conectar GitLab API

2. EXTRACCION (Incremental)
   ├─ Obtener max(updated_at_gitlab) de BD
   ├─ Iterar proyectos/grupos
   ├─ Extraer pipelines desde cursor
   ├─ Extraer jobs para cada pipeline
   └─ Aplicar retries y manejo de rate-limit

3. TRANSFORMACION
   ├─ Mapear datos GitLab → Modelo DB
   ├─ Calcular duraciones y métricas
   ├─ Normalizar referencias
   └─ Validar integridad

4. CARGA (Upsert)
   ├─ Detectar cambios
   ├─ Insert/Update registros
   └─ Mantener ForeignKeys

5. REGISTRAR
   └─ Guardar timestamp en tabla executions
```

### Configuración Principal

```python
# Variables de entorno (.env)
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_DB=gitlab_analytics
POSTGRES_USER=gitlab
POSTGRES_PASSWORD=gitlab

GITLAB_URL=https://gitlab.com
GITLAB_TOKEN=<personal-access-token>
GITLAB_PROJECT_IDS=1234,5678          # O project paths
GITLAB_GROUP_IDS=my-group,sub-group   # Incluye subgrupos

COLLECTOR_INTERVAL_SECONDS=300        # Frecuencia de ejecución
COLLECTOR_RUN_MODE=schedule|once       # Modo daemon o una sola corrida
COLLECTOR_FORCE_FULL_SYNC=false        # Ignorar cursor incremental
GITLAB_INITIAL_LOOKBACK_DAYS=2        # Ventana inicial (BD vacía)
GITLAB_MAX_PIPELINES_PER_PROJECT=100  # Límite por corrida
GITLAB_PER_PAGE=100                    # Paginación API
REQUEST_TIMEOUT_SECONDS=30
LOG_LEVEL=INFO
LOG_FILE=logs/collector.log
STREAMLIT_PORT=8501
```

### Archivos Clave

| Archivo               | Responsabilidad                              |
|----------------------|---------------------------------------------|
| `collector/config.py` | Carga y validación de configuración         |
| `collector/gitlab_client.py` | Comunicación con API GitLab       |
| `collector/extractor.py` | Lógica de extracción (E del ETL)   |
| `collector/transformer.py` | Transformación de datos (T)      |
| `collector/loader.py` | Persistencia en BD (L del ETL)           |
| `collector/scheduler.py` | Scheduling y modo daemon              |
| `collector/logger.py` | Logging estructurado                    |

---

## 📊 Dashboard (Streamlit)

### Arquitectura

```
dashboard/
├── app.py              # Entrypoint principal con filtros globales
├── pages/              # Páginas multi-vista
│   ├── overview.py     # KPIs y resumen
│   ├── pipelines.py    # Tabla filtrable + evolución
│   ├── jobs.py         # Jobs lentos, fallidos, heatmap
│   ├── analytics.py    # DORA metrics
│   ├── failures.py     # Análisis de errores
│   ├── health_history.py  # Historial de salud
│   └── ...
├── components/         # Componentes reutilizables
│   └── kpis.py         # Cards de KPI
├── charts/             # Gráficos Plotly
│   └── figures.py      # Factory de gráficos
├── services/           # Lógica de datos
│   └── data_service.py # Queries a BD
└── styles/
    └── theme.py        # Tema visual
```

### Páginas del Dashboard

| Página                | Descripción                                 |
|--------------------:|---------------------------------------------|
| **Overview**        | KPIs: total pipelines, success rate, failed jobs, duración promedio, coverage, tendencia semanal |
| **Pipelines**       | Tabla filtrable, estado por proyecto, evolución temporal, duración |
| **Jobs**            | Jobs lentos, fallidos, tiempos por stage, heatmap de execuciones |
| **Analytics**       | DORA metrics: lead time, deployment freq., change failure rate, MTTR |
| **Failures**        | Errores frecuentes, pipelines fallidos, logs resumidos, análisis de causa raíz |
| **Health History**  | Tendencias de salud en el tiempo            |
| **Schedules**       | Pipelines programados, próximas ejecuciones |
| **Comparisons**     | Comparativa entre branches/proyectos       |

### Filtros Globales

- Proyectos (multiselect)
- Branches (multiselect)
- Status (multiselect)
- Schedules (multiselect)
- Rango de fechas (desde/hasta)

---

## 🗄️ Base de Datos

### Bootstrap SQL

Ubicación: `sql/init.sql`  
Contiene: Schema inicial, índices, constraints, triggers opcionales.

### Migraciones

```
database/migrations/
├── 001_initial.sql           # Tablas base
├── 002_schedule_executions.sql # Tabla executions
├── 003_html_report_results.sql # Opcional: integración con reportes HTML
└── ...
```

### Conexión

```python
from database.connection import get_session, engine
session = get_session()
# Usar session para queries ORM
```

### Modelos

```python
from database.models import Project, Pipeline, Job, Stage, Schedule
```

---

## 🧪 Testing

### Estructura

```
tests/
├── unit/               # Tests unitarios (lógica pura)
│   ├── test_*.py
├── integration/        # Tests integración (BD + API)
│   └── test_database_models.py
└── conftest.py         # Fixtures pytest
```

### Ejecución

```bash
# Instalar dependencias de prueba
pip install -r requirements.txt pytest

# Ejecutar todos los tests
pytest

# Con cobertura
pytest --cov=collector --cov=database --cov=dashboard

# Tests específicos
pytest tests/unit/test_extractor.py -v
pytest tests/integration/test_database_models.py::TestPipelineModel -v
```

---

## 🚀 Modo de Ejecución

### Local con Docker Compose

```bash
# Copiar configuración
cp .env.example .env
# Editar .env con credenciales de GitLab y BD

# Iniciar servicios
docker compose up --build

# Dashboard en: http://localhost:8501
# PostgreSQL en: localhost:5432
```

### Una sola corrida (one-shot)

```bash
COLLECTOR_RUN_MODE=once docker compose run --rm collector
```

### Daemon (polling incremental)

```bash
COLLECTOR_RUN_MODE=schedule docker compose up --build collector
```

El scheduler ejecutará cada `COLLECTOR_INTERVAL_SECONDS` segundos.

---

## 🔧 Configuración Avanzada

### Variables Opcionales

| Variable                   | Default  | Descripción                           |
|----------------------------|----------|---------------------------------------|
| `GITLAB_INITIAL_LOOKBACK_DAYS` | 2    | Ventana inicial cuando BD está vacía |
| `GITLAB_MAX_PIPELINES_PER_PROJECT` | 100 | Límite de pipelines por corrida  |
| `COLLECTOR_FORCE_FULL_SYNC` | false   | Ignorar cursor, sincronizar todo      |
| `REQUEST_TIMEOUT_SECONDS`  | 30       | Timeout para requests HTTP            |
| `GITLAB_PER_PAGE`          | 100      | Items por página (API)                |

### Troubleshooting Común

| Error                      | Causa                           | Solución                              |
|---------------------------|--------------------------------|--------------------------------------|
| `GITLAB_TOKEN is required` | Token no configurado            | Definir `GITLAB_TOKEN` válido en .env |
| Dashboard sin datos        | Proyectos/grupos incorrectos    | Validar `GITLAB_PROJECT_IDS` o `GITLAB_GROUP_IDS` |
| Error PostgreSQL           | Credenciales o conexión         | Verificar `.env` y healthcheck Docker |
| Rate limit GitLab          | Demasiadas requests             | Aumentar `COLLECTOR_INTERVAL_SECONDS` o reducir proyectos |
| Indexing lento             | Muchos datos                    | Crear índices adicionales en init.sql |

---

## 📁 Estructura de Directorios Completa

```
project/
├── collector/
│   ├── __init__.py
│   ├── config.py              # Configuración centralizada
│   ├── extractor.py           # Lógica de extracción
│   ├── gitlab_client.py        # Wrapper python-gitlab
│   ├── html_report_parser.py   # Parsing de reportes HTML
│   ├── loader.py              # Persistencia DB
│   ├── logger.py              # Logging estructurado
│   ├── schedule_metrics.py     # Cálculo de DORA/métricas
│   ├── scheduler.py           # Scheduler daemon
│   ├── transformer.py         # Transformación de datos
│   └── utils.py               # Utilidades generales
│
├── database/
│   ├── __init__.py
│   ├── connection.py          # Pool de conexiones
│   ├── models.py              # Modelos SQLAlchemy
│   ├── seed.py                # Población de datos
│   └── migrations/
│       ├── 001_initial.sql
│       ├── 002_schedule_executions.sql
│       └── 003_html_report_results.sql
│
├── dashboard/
│   ├── __init__.py
│   ├── app.py                 # Entrypoint Streamlit
│   ├── pages/
│   │   ├── __init__.py
│   │   ├── overview.py
│   │   ├── pipelines.py
│   │   ├── jobs.py
│   │   ├── analytics.py
│   │   ├── failures.py
│   │   ├── health_history.py
│   │   ├── history.py
│   │   ├── schedules.py
│   │   ├── comparisons.py
│   │   └── jobs.py
│   ├── components/
│   │   ├── __init__.py
│   │   └── kpis.py
│   ├── charts/
│   │   ├── __init__.py
│   │   └── figures.py
│   ├── services/
│   │   ├── __init__.py
│   │   └── data_service.py
│   └── styles/
│       ├── __init__.py
│       └── theme.py
│
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── unit/
│   │   └── test_*.py
│   └── integration/
│       └── test_database_models.py
│
├── sql/
│   └── init.sql               # Bootstrap PostgreSQL
│
├── logs/                      # Bitácoras (gitignore)
│
├── .env                       # Configuración local (gitignore)
├── .env.example               # Template de .env
├── pyproject.toml             # Config Ruff + build
├── requirements.txt           # Dependencias pip
├── Dockerfile                 # Imagen Docker
├── docker-compose.yml         # Orquestación
└── README.md                  # Documentación básica
```

---

## 🔌 Dependencias Principales

```
python-gitlab==4.13.0         # API GitLab
SQLAlchemy==2.0.36            # ORM
psycopg2-binary==2.9.10       # Driver PostgreSQL
pandas==2.2.3                 # Transformación datos
streamlit==1.40.2             # Dashboard
plotly==5.24.1                # Gráficos
python-dotenv==1.0.1          # Variables entorno
pytest==8.3.3                 # Testing
tenacity==9.0.0               # Retries
ruff==0.8.1                   # Linter
beautifulsoup4==4.12.3        # Parsing HTML
lxml==5.3.0                   # XML/HTML
```

---

## 📈 Casos de Uso

1. **Monitoreo de Pipelines:** Track en tiempo real de estado, duración, cobertura
2. **Análisis DORA:** Métricas de deployment frequency, lead time, change failure rate
3. **Detección de Fallos:** Identificar jobs fallidos recurrentes y patrones de error
4. **Comparativa:** Análisis comparativo entre branches, proyectos o períodos
5. **Reporting:** Reportes históricos y tendencias de calidad
6. **Auditoría:** Trazabilidad de cambios y ejecuciones

---

## 🎯 Roadmap Potencial

- [ ] Integración con Slack/Teams para alertas
- [ ] API REST para queries programáticas
- [ ] Exportación a Prometheus/Grafana
- [ ] Predicción de fallos con ML
- [ ] SLA tracking y alertas
- [ ] Multi-tenancy
- [ ] Soporte para GitLab self-hosted con SSL custom
- [ ] Compresión histórica de datos antiguos

---

## 📞 Mantenimiento

### Logs

Ubicación: `logs/collector.log`  
Nivel: Configurable por `LOG_LEVEL` env variable

### Health Check

PostgreSQL expone endpoint healthcheck en Docker.  
Collector registra estado en tabla `executions`.

### Performance

- **Índices:** Presentes en `created_at`, `status`, `project_id`, `updated_at_gitlab`
- **Upserts:** Evitan duplicados mediante UniqueConstraint
- **Paginación:** Aplicada en todas las queries a GitLab API

---

## ✅ Checklist de Despliegue

- [ ] GitLab personal access token con permisos de lectura
- [ ] PostgreSQL 12+ accesible en red
- [ ] Docker & Docker Compose instalados
- [ ] `.env` configurado con credenciales
- [ ] Proyectos/grupos listados en `GITLAB_PROJECT_IDS` o `GITLAB_GROUP_IDS`
- [ ] Puerto 8501 disponible (Streamlit)
- [ ] Port 5432 disponible (PostgreSQL)
- [ ] Volúmenes Docker con permisos escritura

---

**Última actualización:** May 18, 2026  
**Mantenedor:** MiEscuela Project  
**Licencia:** Ver LICENSE
