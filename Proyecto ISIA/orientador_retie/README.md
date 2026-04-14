# Orientador RETIE

Sistema de orientación técnica basado en IA Multimodal para el análisis de cumplimiento del **Reglamento Técnico de Instalaciones Eléctricas (RETIE - Resolución 90708 de 2013)** en Colombia.

## Arquitectura

```
orientador_retie/
├── backend/          # API REST (FastAPI) + Pipeline RAG (GPT-4o + ChromaDB)
├── frontend/         # Interfaz de usuario (Streamlit)
├── data/             # PDF del RETIE y scripts de ingestión
├── tests/            # Pruebas de integración E2E
├── setup.cfg         # Configuración de pytest y cobertura
└── docker-compose.yml
```

**Flujo de análisis:**
```
Imagen/Descripción → VisionAnalyzer (GPT-4o) → RetrievalService (ChromaDB RAG) → RetieOrchestrator → AnalysisResponse
```

---

## Instalación de dependencias

```bash
# Desde la raíz del proyecto
pip install -r backend/requirements.txt

# Instalar pytest-cov si no está en el requirements
pip install pytest-cov
```

---

## Ejecución del backend

```bash
cd backend
uvicorn main:app --reload --port 8000
```

O con Docker Compose (recomendado):

```bash
docker-compose up --build
```

La API queda disponible en `http://localhost:8000` con documentación Swagger en `http://localhost:8000/docs`.

---

## Pruebas de Integración y Cobertura de Código

### Ejecutar todas las pruebas con reporte de cobertura

```bash
# Desde la raíz del proyecto
pytest
```

Este comando ejecuta las pruebas definidas en `tests/` y genera tres reportes de cobertura automáticamente:

| Reporte | Ubicación | Uso |
|---------|-----------|-----|
| Terminal | stdout | Revisión rápida durante desarrollo |
| HTML | `htmlcov/index.html` | Exploración visual línea por línea |
| XML | `coverage.xml` | Integración con CI/CD (GitLab, SonarQube) |

### Ver el reporte HTML de cobertura

```bash
# Después de ejecutar pytest, abrir en el navegador:
# Windows
start htmlcov/index.html

# macOS / Linux
open htmlcov/index.html
```

### Ejecutar solo las pruebas de integración E2E

```bash
pytest tests/test_integration_e2e.py -v
```

### Generar reporte de cobertura sin ejecutar pruebas (si ya se generó coverage.xml)

```bash
coverage report --show-missing
coverage html
```

### Verificar umbrales de cobertura

El proyecto está configurado con un umbral mínimo del **60 %** de cobertura (`fail_under = 60` en `setup.cfg`). Si la cobertura cae por debajo, pytest retorna código de salida distinto de cero, lo que falla el pipeline de CI/CD.

---

## Cómo las pruebas validan los requisitos funcionales de seguridad eléctrica

Las pruebas de integración del Orientador RETIE validan de extremo a extremo los requisitos funcionales de negocio vinculados a la seguridad eléctrica colombiana. La suite verifica que el sistema **siempre** incluye una cita explícita a un artículo del RETIE (Resolución 90708 de 2013) en cada respuesta, bloqueando con un guardrail las respuestas del LLM que carezcan de sustento normativo —un riesgo legal relevante dado que recomendar maniobras eléctricas sin base en la norma puede generar responsabilidad civil según la Ley 19 de 1990. Además, se comprueba que la clasificación de riesgo (`bajo / medio / alto / crítico`) es precisa y conservadora: instalaciones con indicadores de peligro inminente (cables quemados, ausencia de puesta a tierra, sobrecalentamiento) escalan correctamente al nivel `crítico` o `alto`, mientras que instalaciones en regla no son sobreclasificadas. El conjunto de pruebas también garantiza la resiliencia del pipeline ante fallos externos: si ChromaDB está vacío o la API de OpenAI supera el timeout configurado, el sistema responde con un error descriptivo en lugar de bloquearse o retornar datos inconsistentes.

---

## Variables de entorno requeridas

Crear un archivo `.env` en la carpeta `backend/`:

```env
OPENAI_API_KEY=sk-xxxxxxxxxxxxxxxxxxxx   # Obligatoria
ENVIRONMENT=development                  # development | staging | production
LOG_LEVEL=INFO                           # DEBUG | INFO | WARNING | ERROR
CHROMA_MODE=local                        # local | http
CHROMA_PERSIST_DIR=./data/vector_db      # solo en modo local
```

---

## Endpoints principales

| Método | Ruta | Descripción |
|--------|------|-------------|
| `GET` | `/health` | Health check (Docker, load balancer) |
| `GET` | `/` | Información de la API |
| `GET` | `/docs` | Documentación Swagger UI |
| `POST` | `/api/v1/analyze` | Análisis de instalación eléctrica |
| `GET` | `/api/v1/analyze/test` | Test de conectividad del router |
