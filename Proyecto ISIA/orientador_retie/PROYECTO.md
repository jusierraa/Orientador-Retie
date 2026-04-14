# Orientador RETIE — Documentación Completa del Proyecto

> Sistema de análisis inteligente de instalaciones eléctricas basado en el
> **Reglamento Técnico de Instalaciones Eléctricas (RETIE)** de Colombia — Resolución 90708 de 2013.

---

## Tabla de Contenidos

1. [¿Qué hace el proyecto?](#1-qué-hace-el-proyecto)
2. [Arquitectura general](#2-arquitectura-general)
3. [Estructura de carpetas](#3-estructura-de-carpetas)
4. [El pipeline RAG paso a paso](#4-el-pipeline-rag-paso-a-paso)
5. [Cómo el Frontend se conecta al Backend](#5-cómo-el-frontend-se-conecta-al-backend)
6. [Estado actual de la implementación](#6-estado-actual-de-la-implementación)
7. [Cómo correrlo en local](#7-cómo-correrlo-en-local)

---

## 1. ¿Qué hace el proyecto?

El usuario sube una **foto de una instalación eléctrica** (tablero, cableado, tomas, etc.) y escribe una descripción del problema. El sistema responde con:

- **Nivel de riesgo**: `bajo`, `medio`, `alto` o `crítico`
- **Recomendación técnica**: qué corregir y cómo
- **Artículo del RETIE**: la norma exacta que aplica
- **Hallazgos específicos**: lista de incumplimientos detectados
- **Score de confianza**: porcentaje de certeza del análisis

Para lograrlo combina tres tecnologías:

| Tecnología | Rol |
|---|---|
| **GPT-4o Vision** | Analiza visualmente la imagen y describe los componentes eléctricos |
| **ChromaDB (RAG)** | Busca en la base de conocimiento del RETIE los artículos más relevantes |
| **GPT-4o (síntesis)** | Une la descripción visual + la norma y genera la recomendación final |

---

## 2. Arquitectura general

```
┌─────────────────────────────────────────────────────────────┐
│                        USUARIO                              │
│           (navegador en http://localhost:8501)              │
└───────────────────────────┬─────────────────────────────────┘
                            │  sube imagen + descripción
                            ▼
┌─────────────────────────────────────────────────────────────┐
│               FRONTEND — Streamlit (puerto 8501)            │
│  frontend/app.py                                            │
│  - Muestra formulario de carga de imagen                    │
│  - Envía POST /api/v1/analyze al backend                    │
│  - Renderiza el resultado con estilos HTML/CSS              │
└───────────────────────────┬─────────────────────────────────┘
                            │  HTTP POST (multipart/json)
                            ▼
┌─────────────────────────────────────────────────────────────┐
│               BACKEND — FastAPI (puerto 8000)               │
│  backend/main.py → api/v1/endpoints/orientador.py           │
│                                                             │
│   ┌─────────────────────────────────────────────────────┐   │
│   │              RetieOrchestrator                      │   │
│   │  services/orchestrator.py                           │   │
│   │                                                     │   │
│   │  Paso 1: VisionAnalyzer  ──────────► OpenAI         │   │
│   │          services/vision_service.py   GPT-4o Vision │   │
│   │                ↓                                    │   │
│   │  Paso 2: RetrievalService ─────────► ChromaDB       │   │
│   │          services/retrieval_service.py              │   │
│   │                ↓                                    │   │
│   │  Paso 3: GPT-4o síntesis ──────────► OpenAI         │   │
│   │          (en el mismo orchestrator)   GPT-4o        │   │
│   └─────────────────────────────────────────────────────┘   │
└───────────────────────────┬─────────────────────────────────┘
                            │  similarity_search
                            ▼
┌─────────────────────────────────────────────────────────────┐
│            ChromaDB — Vector DB (puerto 8001)               │
│  Contiene los fragmentos del PDF del RETIE vectorizados     │
│  con embeddings de OpenAI (text-embedding-3-small, 1536d)   │
└─────────────────────────────────────────────────────────────┘
```

---

## 3. Estructura de carpetas

```
orientador_retie/
│
├── backend/                    ← API REST (FastAPI)
│   ├── main.py                 ← Punto de entrada, configura app y CORS
│   ├── config.py               ← Variables de entorno (Pydantic Settings)
│   ├── schemas.py              ← Modelos de datos Request/Response
│   ├── prompts_config.py       ← Prompts de GPT-4o centralizados
│   │
│   ├── api/v1/
│   │   └── endpoints/
│   │       └── orientador.py   ← Endpoint POST /api/v1/analyze
│   │
│   ├── services/
│   │   ├── orchestrator.py     ← Coordina el pipeline completo (3 pasos)
│   │   ├── vision_service.py   ← Llama a GPT-4o Vision con la imagen
│   │   └── retrieval_service.py← Consulta ChromaDB y retorna fragmentos RETIE
│   │
│   └── rag/
│       ├── vector_store.py     ← Maneja ChromaDB + embeddings OpenAI
│       └── document_processor.py ← Carga y divide el PDF del RETIE en chunks
│
├── frontend/
│   └── app.py                  ← UI completa en Streamlit
│
├── data/
│   ├── raw/                    ← Aquí va el PDF: RETIE.pdf
│   └── scripts/
│       ├── ingest_retie.py     ← Paso 1: Procesa el PDF → chunks
│       └── vectorize_retie.py  ← Paso 2: Vectoriza chunks → ChromaDB
│
├── tests/                      ← Pruebas unitarias (pytest)
├── docker-compose.yml          ← Orquesta los 3 servicios (Docker)
├── .env                        ← Variables secretas (NO subir a git)
└── .gitlab-ci.yml              ← Pipeline CI/CD (lint → test → build)
```

---

## 4. El pipeline RAG paso a paso

RAG significa **Retrieval-Augmented Generation**: en lugar de que el LLM responda solo con su conocimiento general, primero *recupera* fragmentos reales del RETIE y luego *genera* la respuesta con ese contexto.

### 4.1 Preparación (se hace UNA sola vez antes de arrancar)

```
[RETIE.pdf]
    │
    ▼  ingest_retie.py
    │  RetieDocumentProcessor (rag/document_processor.py)
    │  - Carga el PDF con PyPDFLoader (LangChain)
    │  - Divide en chunks de 1000 chars con 200 chars de solapamiento
    │  - Usa separadores semánticos: \n\n → \n → . → " "
    │
    ▼  vectorize_retie.py
       RetieVectorStore (rag/vector_store.py)
       OpenAIEmbeddingAdapter
       - Llama a text-embedding-3-small para cada chunk (1536 dimensiones)
       - Guarda los vectores en ChromaDB (colección: "retie_normativa")
       - Persiste en disco (modo local) o en Docker (modo http)
```

### 4.2 Procesamiento de cada solicitud

Cuando el usuario envía una imagen + descripción:

```
PASO 1 — VISIÓN (vision_service.py)
  - Codifica la imagen a Base64
  - Envía a GPT-4o con el prompt de inspector RETIE:
      "Identifica componentes, estado técnico, posibles incumplimientos..."
  - Retorna: descripción técnica en texto (ej: "Cable sin aislamiento en tablero")

          ↓

PASO 2 — RECUPERACIÓN RAG (retrieval_service.py → vector_store.py)
  - Toma el texto del hallazgo del paso 1
  - Lo convierte en embedding con text-embedding-3-small
  - Hace similarity_search en ChromaDB (top_k=3 fragmentos más similares)
  - Retorna: List[RetieFragment] con los artículos más relevantes del RETIE

          ↓

PASO 3 — SÍNTESIS (orchestrator.py)
  - Construye un prompt que incluye:
      • Descripción visual del paso 1
      • Fragmentos del RETIE del paso 2
      • Descripción del usuario
  - Llama a GPT-4o (modo texto)
  - Parsea el JSON de respuesta con validate_synthesis_output()
  - Retorna: AnalysisResponse completo
```

### 4.3 Clase por clase del RAG

| Clase | Archivo | Responsabilidad |
|---|---|---|
| `RetieDocumentProcessor` | `rag/document_processor.py` | Carga PDF y divide en chunks |
| `OpenAIEmbeddingAdapter` | `rag/vector_store.py` | Wrapper sobre `text-embedding-3-small` |
| `RetieVectorStore` | `rag/vector_store.py` | CRUD sobre ChromaDB (singleton) |
| `RetrievalService` | `services/retrieval_service.py` | Busca fragmentos relevantes |
| `VisionAnalyzer` | `services/vision_service.py` | Analiza imágenes con GPT-4o Vision |
| `RetieOrchestrator` | `services/orchestrator.py` | Coordina los 3 pasos del pipeline |

---

## 5. Cómo el Frontend se conecta al Backend

```
frontend/app.py
    │
    │  1. El usuario sube imagen (st.file_uploader)
    │     y escribe descripción + contexto
    │
    │  2. Al hacer clic en "Analizar instalación":
    │     - Lee los bytes de la imagen con uploaded_file.read()
    │     - Construye un multipart/form-data o JSON con:
    │         { description, image_name, user_context }
    │
    │  3. Hace HTTP POST a:
    │     http://localhost:8000/api/v1/analyze
    │         (o http://backend:8000 dentro de Docker)
    │
    │  4. Espera la respuesta JSON (AnalysisResponse):
    │     {
    │       "analysis_id": "uuid",
    │       "risk_level": "medio",
    │       "technical_recommendation": "...",
    │       "retie_article": { "article_number": "10.3.2", ... },
    │       "findings": ["hallazgo 1", "hallazgo 2"],
    │       "confidence_score": 87.3,
    │       "timestamp": "2026-04-14T..."
    │     }
    │
    │  5. Renderiza el resultado con tarjetas HTML/CSS personalizadas:
    │     - Badge de nivel de riesgo con color (verde/amarillo/rojo)
    │     - Recomendación técnica
    │     - Artículo RETIE referenciado
    │     - Lista de hallazgos
    │     - Barra de confianza
    │
```

El backend tiene CORS configurado para aceptar peticiones desde:
- `http://localhost:8501` (Streamlit local)
- `http://frontend:8501` (Streamlit en Docker)

---

## 6. Estado actual de la implementación

> **Importante**: El endpoint `/api/v1/analyze` actual es un **MOCK**.
> Retorna respuestas simuladas basadas en palabras clave, NO llama a OpenAI ni ChromaDB todavía.

| Componente | Estado |
|---|---|
| FastAPI + rutas | ✅ Implementado |
| Schemas Pydantic | ✅ Implementado |
| CORS configurado | ✅ Implementado |
| Streamlit UI | ✅ Implementado |
| RetieDocumentProcessor | ✅ Implementado |
| RetieVectorStore (ChromaDB) | ✅ Implementado |
| VisionAnalyzer (GPT-4o Vision) | ✅ Implementado |
| RetrievalService | ✅ Implementado |
| RetieOrchestrator (pipeline completo) | ✅ Implementado |
| Endpoint conectado al Orchestrator real | ⚠️ Mock (pendiente de integrar) |
| PDF del RETIE en `data/raw/` | ⚠️ Debe colocarse manualmente |

---

## 7. Cómo correrlo en local

### Requisitos previos

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) instalado y corriendo
- Cuenta de OpenAI con una API Key válida
- Git

### Paso 1 — Clonar el repositorio

```bash
git clone https://gitlab.com/jamoralesh/orientador_retie.git
cd orientador_retie
```

### Paso 2 — Crear el archivo `.env`

Crea un archivo llamado `.env` en la raíz del proyecto (`orientador_retie/.env`):

```env
# Obligatorio: tu API Key de OpenAI
OPENAI_API_KEY=sk-proj-xxxxxxxxxxxxxxxxxxxxxxxx

# Opcionales (ya tienen valores por defecto)
ENVIRONMENT=development
LOG_LEVEL=INFO
CORS_ORIGINS=http://localhost:8501
```

> **Nunca subas este archivo a git.** Ya está en el `.gitignore`.

### Paso 3 — (Opcional) Colocar el PDF del RETIE

Para que el RAG funcione con la normativa real, coloca el PDF del RETIE en:

```
data/raw/RETIE.pdf
```

Puedes descargarlo del sitio del [Ministerio de Minas y Energía de Colombia](https://www.minenergia.gov.co).

### Paso 4 — (Opcional) Vectorizar el RETIE

Este paso solo es necesario si colocaste el PDF. Ejecuta una sola vez:

```bash
# Desde la carpeta orientador_retie/
python data/scripts/ingest_retie.py
python data/scripts/vectorize_retie.py
```

Esto procesa el PDF y llena ChromaDB con los embeddings del RETIE.

### Paso 5 — Levantar todos los servicios con Docker

```bash
# Desde la carpeta orientador_retie/
docker compose up --build
```

Docker levantará 3 contenedores:

| Contenedor | Puerto | Descripción |
|---|---|---|
| `orientador_retie_backend` | `8000` | API FastAPI |
| `orientador_retie_chromadb` | `8001` | Base de datos vectorial |
| `orientador_retie_frontend` | `8501` | Interfaz Streamlit |

El orden de arranque es: ChromaDB → Backend → Frontend (por `depends_on`).

### Paso 6 — Abrir la aplicación

Una vez que los tres contenedores estén `healthy`, abre el navegador:

```
http://localhost:8501
```

Verás la interfaz del Orientador RETIE lista para usar.

### URLs útiles

| URL | Descripción |
|---|---|
| `http://localhost:8501` | Aplicación principal (Streamlit) |
| `http://localhost:8000/docs` | Documentación interactiva de la API (Swagger) |
| `http://localhost:8000/redoc` | Documentación alternativa (ReDoc) |
| `http://localhost:8000/health` | Health check del backend |
| `http://localhost:8001/api/v1/heartbeat` | Health check de ChromaDB |

---

### Opción alternativa: correr sin Docker (modo desarrollo)

Si prefieres no usar Docker, puedes correr cada servicio por separado:

```powershell
# 1. Crear y activar entorno virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. Correr el backend (en una terminal)
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000 --reload

# 4. Correr el frontend (en otra terminal)
cd frontend
streamlit run app.py --server.port 8501
```

> En este modo, ChromaDB corre en modo local (datos en disco), no necesitas el contenedor Docker de ChromaDB.

---

### Correr los tests

```powershell
# Desde la raíz orientador_retie/
pip install pytest pytest-asyncio httpx
pytest tests/ -v
```

---

### Detener los servicios

```bash
# Detener y eliminar contenedores
docker compose down

# Detener y eliminar contenedores + volúmenes (borra los datos de ChromaDB)
docker compose down -v
```
