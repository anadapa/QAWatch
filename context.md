# Context.md - Información para Futuras Iteraciones

**Fecha de Creación:** May 18, 2026  
**Proyecto:** GitLab Pipeline Analytics  
**Última Actualización:** May 18, 2026

---

## 🎯 Propósito de Este Documento

Archivo de contexto rápido para nuevos desarrolladores o futuras sesiones de trabajo.  
Contiene estado actual, decisiones técnicas, limitaciones conocidas y puntos de entrada.

---

## 📊 Estado Actual del Proyecto

### Completitud

- [x] **Collector ETL:** Funcional, modo incremental estable
- [x] **Database Models:** Completos con relaciones, índices, constraints
- [x] **Dashboard Streamlit:** Multi-página con filtros globales
- [x] **Docker Compose:** Local development setup
- [x] **Logging:** Estructurado con niveles configurables
- [x] **Testing:** Base pytest implementada (unit + integration)
- [ ] **API REST:** No implementada (roadmap)
- [ ] **Alertas:** No implementadas (roadmap)
- [ ] **ML Prediction:** No implementada (roadmap)

### Versiones Críticas

| Componente     | Versión | Restricción               |
|----------------|---------|---------------------------|
| Python         | 3.12    | Requerida                 |
| PostgreSQL     | 12+     | Compatible                |
| Streamlit      | 1.40.2  | Última stable             |
| SQLAlchemy     | 2.0.36  | Sintaxis moderna (2.0)    |
| Docker Compose | -       | Cualquier versión reciente |

---

## 🔑 Decisiones Técnicas Clave

### 1. Modelo Incremental (Collector)

**Decisión:** Usar `updated_at_gitlab` como cursor incremental

**Razón:** Minimizar carga de API, evitar sincronización full en cada corrida

**Implicación:** 
- La BD debe persistir `updated_at_gitlab` en tabla `executions`
- Primera corrida usa `GITLAB_INITIAL_LOOKBACK_DAYS` para ventana
- Cambios en GitLab posteriores a última sincronización se capturan automáticamente

**Limitación:** Datos eliminados en GitLab no se eliminan en BD (considerar soft-delete si es necesario)

---

### 2. Upsert Pattern (Loader)

**Decisión:** Usar ON CONFLICT DO UPDATE para PostgreSQL

**Razón:** Evitar duplicados, mantener actualización de datos

**Implicación:** Cada registro tiene `UniqueConstraint` (ej: `gitlab_schedule_id`, `path_with_namespace`)

**Código típico:**
```python
insert_stmt = insert(Pipeline).values(...)
insert_stmt = insert_stmt.on_conflict_do_update(
    index_elements=['id'],
    set_={col: col for col in Pipeline.__table__.columns}
)
session.execute(insert_stmt)
```

---

### 3. Streamlit para Dashboard

**Decisión:** Streamlit over Flask/FastAPI

**Razón:** Prototipado rápido, menos boilerplate, ideal para analytics

**Implicación:**
- No escalable a cientos de usuarios concurrentes
- Recargas full en cada interacción (cacheado con `@st.cache_data`)
- Ideal para equipos internos de 5-20 usuarios

**Alternativa futura:** Migrar a Dash/Plotly o FastAPI + React si se necesita escala

---

### 4. SQLAlchemy ORM (vs Raw SQL)

**Decisión:** Modelos declarativos SQLAlchemy

**Razón:** Type safety, abstracción DB, relaciones automáticas

**Implicación:** 
- Queries complejas pueden ser verbosas
- Migrations manuales en `database/migrations/`
- No se usa Alembic (out of scope)

---

## 🏗️ Decisiones de Arquitectura

### Separación de Concerns

```
collector/     → Extracción + Transformación (ETL puro)
database/      → Modelos + Persistencia
dashboard/     → Presentación + Filtros
tests/         → Validación
```

**Ventaja:** Cada capa puede evolucionarse independientemente

---

### Configuración Centralizada (config.py)

**Decisión:** Todas las env vars en un `@dataclass` congelado

**Razón:** Single source of truth, validación en inicialización

**Patrón:**
```python
from collector.config import get_settings
settings = get_settings()  # Singleton cacheado
db_url = settings.database_url
```

---

### Scheduler Daemon

**Decisión:** `tenacity` para retries + `schedule` library para polling

**Razón:** Simplicidad, no requiere Celery/RabbitMQ

**Implicación:** Single-process, no distribuido. Si se necesita multi-worker, considerar Celery.

---

## ⚠️ Limitaciones Conocidas

### 1. GitLab API Rate Limiting

**Problema:** 300 requests/min por token

**Impacto:** Con muchos proyectos, puede no alcanzar todos en una corrida

**Solución Actual:**
```python
GITLAB_MAX_PIPELINES_PER_PROJECT=100  # Limitar pipelines por proyecto
COLLECTOR_INTERVAL_SECONDS=300        # Esperar 5 min entre corridas
```

**Solución Futura:** 
- Usar GraphQL API (menos requests)
- Webhooks para notificaciones push (no polling)

---

### 2. Dashboard Streamlit - Rendimiento

**Problema:** Recargas full del script en cada interacción

**Impacto:** Queries grandes (>100K registros) pueden ser lentas

**Solución Actual:** `@st.cache_data` + agregaciones en BD

**Solución Futura:** 
- Migrar a Dash/Plotly
- Pre-agregar datos en tabla de mart
- Implementar paginación front-end

---

### 3. Historización

**Problema:** Datos eliminados en GitLab permanecen en BD

**Impacto:** BD crece indefinidamente, consultas lentas después de años

**Solución Actual:** Ninguna (arquitectura de sólo inserción/actualización)

**Solución Futura:**
```sql
ALTER TABLE pipelines ADD COLUMN deleted_at TIMESTAMP NULL;
-- Soft deletes en lugar de hard deletes
```

---

### 4. Escalabilidad Horizontal

**Problema:** Collector es un solo pod/proceso

**Impacto:** No se puede paralelizar por proyecto

**Solución Actual:** Aceptable para <100 proyectos

**Solución Futura:** Celery con múltiples workers por proyecto

---

## 🚨 Gotchas Comunes

### 1. Conexión PostgreSQL

**Error:** `could not translate host name "postgres" to address`

**Causa:** DNS no resuelve `postgres` (fuera del Docker network)

**Solución:** 
```bash
# Dentro de Docker: postgres (hostname del servicio)
# Desde host local: localhost o 127.0.0.1
```

---

### 2. GITLAB_TOKEN con Permisos Insuficientes

**Error:** `Unauthorized (401)`

**Causa:** Token sin permisos `read_api`

**Solución:** Generar nuevo token en GitLab con scopes: `api`, `read_api`, `read_repository`

---

### 3. ENV Variables No Cargadas

**Error:** `GITLAB_TOKEN is required`

**Causa:** `.env` no en raíz del proyecto o not loaded

**Solución:**
```bash
# Verificar que existe
ls -la .env

# Recargar si cambió
docker compose down && docker compose up --build
```

---

### 4. Índices No Creados

**Error:** Queries lentas después de millones de registros

**Causa:** `init.sql` no ejecutado o índices olvidados

**Solución:**
```sql
CREATE INDEX idx_pipelines_created_at ON pipelines(created_at);
CREATE INDEX idx_jobs_status ON jobs(status);
-- Consultar EXPLAIN PLAN para queries lentas
```

---

## 📝 Convenciones de Código

### Python

```python
# Imports: stdlib, third-party, local
from __future__ import annotations
import os
from dataclasses import dataclass
from datetime import datetime

import streamlit as st
from sqlalchemy import DateTime

from database.models import Project
```

### Naming

- **Functions:** `snake_case` (extract_pipelines)
- **Classes:** `PascalCase` (GitlabClient, PipelineExtractor)
- **Constants:** `UPPER_SNAKE_CASE` (DEFAULT_TIMEOUT)
- **Private:** `_leading_underscore` (_parse_error)

### Docstrings

```python
def extract_pipelines(project_ids: list[str]) -> list[dict]:
    """Extract pipelines from GitLab for given project IDs.
    
    Args:
        project_ids: List of GitLab project IDs or paths.
        
    Returns:
        List of pipeline dictionaries with metadata.
        
    Raises:
        GitlabError: If API call fails.
    """
    pass
```

### Type Hints

Siempre usar type hints (PEP 484).

```python
def load_data(session: Session, records: list[dict]) -> int:
    """Return count of inserted records."""
    return len(records)
```

---

## 🔍 Puntos de Entrada Clave

### Para Agregar Nueva Página al Dashboard

1. Crear archivo en `dashboard/pages/my_page.py`
2. Importar al inicio: `import streamlit as st`
3. Usar filtros globales de `st.session_state`
4. Importar queries de `dashboard.services.data_service`
5. Streamlit auto-detecta página (aparece en sidebar)

**Ejemplo:**
```python
# dashboard/pages/my_page.py
import streamlit as st
from dashboard.services.data_service import get_pipelines

st.title("Mi Nueva Página")
pipelines = get_pipelines(
    project_filter=st.session_state.get("projects_filter", [])
)
st.dataframe(pipelines)
```

---

### Para Agregar Métrica DORA

1. Extender `collector/schedule_metrics.py`
2. Implementar función `calculate_xxx_time(session: Session) -> float`
3. Guardar en tabla `metrics` con timestamp
4. Renderizar en `dashboard/pages/analytics.py`

---

### Para Agregar Tabla a BD

1. Definir modelo en `database/models.py`
2. Crear migración en `database/migrations/NNN_description.sql`
3. Ejecutar migración: `docker compose exec postgres psql -U $POSTGRES_USER -d $POSTGRES_DB < migration.sql`
4. Actualizar `database/seed.py` si requiere datos iniciales

---

## 🐛 Debugging

### Logs

```bash
# Ver logs del collector
docker compose logs collector -f

# Logs en archivo
tail -f logs/collector.log

# Con grep
grep ERROR logs/collector.log
```

### PostgreSQL Direct

```bash
# Conectar a BD
docker compose exec postgres psql -U gitlab -d gitlab_analytics

# Queries útiles
SELECT COUNT(*) FROM pipelines;
SELECT MAX(updated_at_gitlab) FROM pipelines;
SELECT * FROM executions ORDER BY created_at_db DESC LIMIT 5;
```

### Debugger Python

```python
import pdb
pdb.set_trace()  # Punto de ruptura

# O usar VS Code debugger con launch config
```

---

## 📦 Versionado de Dependencias

### Actualizar Dependencias

```bash
# En requirements.txt, usar version constraints
python-gitlab>=4.13.0,<5.0.0  # Major version pinned
SQLAlchemy>=2.0.36,<2.1.0     # Minor version pinned (breaking changes posibles)
streamlit>=1.40.2              # Puede flotar, menos crítico para API

# Verificar compatibilidad después de upgrade
pytest

# Commit si tests pasan
git add requirements.txt
git commit -m "chore: upgrade python-gitlab to 4.14.0"
```

---

## 🎓 Recursos Útiles

| Recurso                    | Link/Ubicación             |
|----------------------------|----------------------------|
| GitLab API Docs            | https://docs.gitlab.com/ee/api/ |
| SQLAlchemy Docs            | https://docs.sqlalchemy.org/   |
| Streamlit Docs             | https://docs.streamlit.io/     |
| Plotly Docs                | https://plotly.com/python/     |
| python-gitlab Docs         | https://python-gitlab.readthedocs.io/ |
| Proyecto README            | [README.md](./README.md)       |
| Documentación Completa     | [schedule.md](./schedule.md)   |

---

## 🚀 Quick Start para Nuevo Developer

1. **Clonar + Setup Env:**
   ```bash
   git clone <repo>
   cd project
   cp .env.example .env
   # Editar .env con GitLab token y config
   ```

2. **Iniciar Servicios:**
   ```bash
   docker compose up --build
   ```

3. **Verificar Estado:**
   ```bash
   # Dashboard: http://localhost:8501
   # PostgreSQL: localhost:5432 (dentro Docker o via tunnel)
   ```

4. **Una Corrida de Collector:**
   ```bash
   COLLECTOR_RUN_MODE=once docker compose run --rm collector
   ```

5. **Ver Logs:**
   ```bash
   docker compose logs collector -f
   ```

6. **Ejecutar Tests:**
   ```bash
   docker compose exec collector pytest -v
   ```

---

## ✅ Checklist Antes de Deployar

- [ ] Todos los tests pasan (`pytest`)
- [ ] Linter limpio (`ruff check`)
- [ ] `.env` con credenciales correctas (no commitear)
- [ ] PostgreSQL accesible desde target environment
- [ ] GitLab token válido y con permisos
- [ ] Volúmenes Docker con permisos de escritura
- [ ] Puertos 8501 (Streamlit) y 5432 (PostgreSQL) disponibles
- [ ] Revisar logs de primer collector run
- [ ] Dashboard carga sin errores
- [ ] Database no corruptida (verify schema)

---

## 📞 Preguntas Frecuentes

**P: ¿Cómo agrego un nuevo proyecto a la recopilación?**  
R: Actualizar `GITLAB_PROJECT_IDS` o `GITLAB_GROUP_IDS` en `.env`, reiniciar collector. Próxima corrida incluirá ese proyecto.

**P: ¿Se pueden eliminar datos viejos?**  
R: Sí, con `DELETE FROM pipelines WHERE created_at < '2024-01-01'`. Pero actualmente no hay archiving automático.

**P: ¿Cómo acelero el dashboard?**  
R: 1) Usar filtros para reducir datos. 2) Pre-agregar en tabla `metrics`. 3) Implementar pagination front-end.

**P: ¿Puedo usar SQLite en lugar de PostgreSQL?**  
R: No recomendado, falta support para `ON CONFLICT DO UPDATE`. Usar PostgreSQL 12+.

**P: ¿Cómo monitoreo la salud del collector?**  
R: Revisar tabla `executions` (última corrida), logs de error, y alertas si `timestamp` > 2 * `COLLECTOR_INTERVAL_SECONDS`.

---

## 🔄 Ciclo de Desarrollo Típico

```
1. Crear feature branch
2. Implementar cambios en collector/, database/, o dashboard/
3. Actualizar tests (tests/unit/ o tests/integration/)
4. Ejecutar: pytest, ruff check
5. Prueba manual en Docker Compose
6. Commit y PR
7. Deploy a staging/prod
```

---

## 📋 Próximas Prioridades (Sugeridas)

1. **Agregar alertas Slack:** Notificar cuando `success_rate < 80%`
2. **Implementar API REST:** Queries programáticas (GraphQL opcional)
3. **Optimizar dashboard:** Paginación, caching más agresivo
4. **Histórico:** Soft deletes + archiving de datos viejos
5. **Testing:** Aumentar cobertura a 80%+

---

**Documento generado:** May 18, 2026  
**Para dudas o actualizaciones:** Consultar schedule.md o README.md  
**Estado:** Producción-ready
