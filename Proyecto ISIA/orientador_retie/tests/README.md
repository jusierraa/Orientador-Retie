# Orientador RETIE — Guía de Pruebas de Integración

Este documento explica cómo ejecutar la suite completa de pruebas **sin necesitar Python instalado localmente**, usando Docker o el pipeline de GitLab CI/CD.

---

## Contenido de la suite

| Bloque | Tests | Qué valida |
|--------|-------|------------|
| `TestAPIEndpoints` | 16 | Endpoints HTTP, clasificación de riesgo, validación de entrada |
| `TestOrchestratorPipeline` | 8 | Pipeline RAG E2E (visión → recuperación → síntesis) |
| `TestRetrievalService` | 5 | Recuperación semántica con ChromaDB mockeado |
| `TestVisionService` | 5 | Codificación Base64, detección de MIME type |
| `TestSchemaValidation` | 8 | Modelos Pydantic, restricciones de dominio |
| `TestPromptValidation` | 5 | Guardrails anti-alucinación del LLM |
| **Total** | **47** | **64 % de cobertura de código** |

---

## Opción A — Docker (recomendada, sin Python local)

### Requisitos previos
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) instalado y corriendo.
- Acceso a internet (primera vez descarga la imagen `python:3.11-slim`).

### Paso 1 — Construir la imagen de pruebas

Abre una terminal (PowerShell, CMD o Terminal de VS Code) en la **raíz del proyecto**:

```powershell
docker build -f Dockerfile.test -t retie-tests .
```

> Solo necesitas repetir este paso si cambias `requirements.txt` o el `Dockerfile.test`.

### Paso 2 — Ejecutar las pruebas

```powershell
docker run --rm retie-tests
```

Verás en consola el resultado de los 47 tests y el resumen de cobertura por archivo.

### Paso 3 — Obtener el reporte HTML de cobertura

```powershell
# Copia el reporte HTML a tu carpeta local
docker run --rm -v "${PWD}/htmlcov:/app/htmlcov" retie-tests

# Abre el reporte en el navegador (Windows)
start htmlcov/index.html
```

El reporte muestra línea por línea qué código está cubierto (verde) y qué no (rojo).

### Referencia rápida de comandos Docker

```powershell
# Reconstruir imagen (tras cambios en dependencias)
docker build -f Dockerfile.test -t retie-tests . --no-cache

# Solo ver resumen de cobertura sin reporte HTML
docker run --rm retie-tests python -m pytest tests/ -v --no-cov

# Ejecutar un bloque específico de tests
docker run --rm retie-tests python -m pytest tests/ -v -k "TestAPIEndpoints"

# Ejecutar un test específico
docker run --rm retie-tests python -m pytest tests/ -v -k "test_health_check_returns_healthy"
```

---

## Opción B — GitLab CI/CD (automatizado en cada push)

El proyecto incluye `.gitlab-ci.yml` que ejecuta las pruebas automáticamente en los servidores de GitLab cada vez que se hace `git push`.

### Cómo funciona el pipeline

```
git push
    │
    ▼
┌─────────┐    ┌──────────┐    ┌────────┐    ┌────────┐
│  lint   │ -> │   test   │ -> │ build  │ -> │ deploy │
│ (Black) │    │ (pytest) │    │(Docker)│    │(manual)│
│ (Flake8)│    │ (cov≥60%)│    │        │    │        │
└─────────┘    └──────────┘    └────────┘    └────────┘
```

Si cualquier etapa falla, las siguientes no se ejecutan y el merge queda bloqueado.

### Paso 1 — Subir el código a GitLab

```bash
git add .
git commit -m "test: agregar pruebas de integración"
git push origin feature/pruebas_integracion_reportes_cobertura
```

### Paso 2 — Ver el pipeline en GitLab

1. Ir al repositorio en GitLab
2. Menú lateral → **CI/CD → Pipelines**
3. Hacer clic en el pipeline más reciente
4. Hacer clic en el job **`test:backend:unit`**

Verás la salida completa de pytest con el porcentaje de cobertura.

### Paso 3 — Descargar el reporte HTML

En la página del job completado:

1. Sección **Artifacts** (esquina derecha)
2. Descargar `htmlcov/` → contiene el reporte completo de cobertura

GitLab también muestra el badge de cobertura automáticamente en la página del merge request.

### Ajuste necesario en `.gitlab-ci.yml`

El pipeline actual busca tests en `backend/tests/`. Como los tests están en `tests/` (raíz), ajusta estas líneas en `.gitlab-ci.yml`:

```yaml
# Cambiar esto:
- cd backend
- pytest tests/ --cov=. ...

# Por esto:
- pytest tests/ --cov=backend ...
```

---

## Estructura de archivos de pruebas

```
tests/
├── README.md              ← este archivo
├── conftest.py            ← fixtures compartidos y configuración del entorno
└── test_integration_e2e.py ← 47 pruebas organizadas en 6 clases

Dockerfile.test            ← imagen Docker para ejecutar las pruebas
setup.cfg                  ← configuración de pytest-cov (umbral 60%)
coverage.xml               ← reporte XML (generado al correr pytest)
htmlcov/                   ← reporte HTML (generado al correr pytest)
```

---

## Qué validan estas pruebas (contexto de negocio)

Las pruebas verifican que el sistema cumple los requisitos funcionales de **seguridad eléctrica** del RETIE (Resolución 90708 de 2013):

- **Cita normativa obligatoria**: cada respuesta incluye referencia explícita a un artículo del RETIE. El guardrail anti-alucinación bloquea respuestas sin sustento normativo.
- **Clasificación de riesgo precisa**: instalaciones con peligro inminente (cables quemados, sin puesta a tierra) escalan correctamente a nivel `crítico` o `alto`.
- **Resiliencia del pipeline**: si ChromaDB está vacío o la API de OpenAI supera el timeout, el sistema responde con error descriptivo en lugar de bloquearse.
- **Validación de entrada**: descripciones malformadas se rechazan antes de consumir tokens de OpenAI (HTTP 422).
