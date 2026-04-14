# 🔧 Backend - Orientador RETIE

## 📋 Descripción

Backend desarrollado con **FastAPI** que implementa el análisis de instalaciones eléctricas mediante IA multimodal (GPT-4o Vision) y RAG (Retrieval-Augmented Generation) con ChromaDB.

## 🏗️ Arquitectura - Clean Architecture

```
backend/
├── main.py                    # Punto de entrada FastAPI
├── config.py                  # Gestión de configuración (Pydantic Settings)
├── schemas.py                 # Modelos Pydantic (DTOs)
│
├── api/                       # Capa de presentación (HTTP)
│   └── v1/
│       ├── api.py            # Agregador de routers
│       └── endpoints/
│           └── orientador.py  # Endpoint POST /analyze
│
├── services/                  # Capa de lógica de negocio (TODO)
│   ├── openai_service.py     # Integración con GPT-4o Vision
│   └── rag_service.py        # Lógica RAG con ChromaDB
│
├── models/                    # Modelos de dominio (TODO)
│   └── retie_models.py       # Entidades del dominio RETIE
│
└── utils/                     # Utilidades transversales (TODO)
    ├── logger.py             # Logging centralizado
    └── validators.py         # Validadores personalizados
```

## 🚀 Ejecución Local

### Opción 1: Con Docker (Recomendado)

```bash
# Desde la raíz del proyecto
docker-compose up backend -d

# Ver logs
docker-compose logs -f backend
```

### Opción 2: Sin Docker

```bash
cd backend

# Crear entorno virtual
python -m venv .venv
.venv\Scripts\activate  # Windows
source .venv/bin/activate  # Linux/macOS

# Instalar dependencias
pip install -r requirements.txt

# Configurar variables de entorno
cp ../.env.example ../.env
# Editar .env y configurar OPENAI_API_KEY

# Ejecutar servidor
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## 🌐 Endpoints Disponibles

### Health Check
```http
GET /health
```

**Respuesta:**
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "message": "Orientador RETIE API is running"
}
```

### Análisis de Instalación (MOCK)
```http
POST /api/v1/analyze
Content-Type: application/json

{
  "description": "Panel eléctrico residencial con múltiples breakers",
  "image_name": "panel_electrico.jpg",
  "user_context": "Vivienda unifamiliar en Bogotá"
}
```

**Respuesta:**
```json
{
  "analysis_id": "uuid-1234",
  "risk_level": "medio",
  "technical_recommendation": "Se recomienda instalar protección diferencial...",
  "retie_article": {
    "article_number": "10.3.2",
    "article_title": "Protección contra contactos indirectos",
    "article_text": "Toda instalación debe contar con..."
  },
  "findings": [
    "Ausencia de protección diferencial",
    "Cableado sin identificación de colores"
  ],
  "confidence_score": 87.3,
  "timestamp": "2026-04-12T10:30:00Z"
}
```

## 📚 Documentación Swagger

Una vez levantado el servidor, accede a:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **OpenAPI JSON**: http://localhost:8000/openapi.json

## 🔐 Configuración (Variables de Entorno)

| Variable | Descripción | Requerida | Default |
|----------|-------------|-----------|---------|
| `OPENAI_API_KEY` | Clave de API de OpenAI | ✅ Sí | - |
| `ENVIRONMENT` | development, staging, production | ❌ No | development |
| `LOG_LEVEL` | DEBUG, INFO, WARNING, ERROR | ❌ No | INFO |
| `CHROMA_HOST` | Host de ChromaDB | ❌ No | chromadb |
| `CHROMA_PORT` | Puerto de ChromaDB | ❌ No | 8000 |
| `CORS_ORIGINS` | Orígenes permitidos para CORS | ❌ No | http://localhost:8501 |

### Validación de Configuración

El archivo `config.py` valida automáticamente:

- ✅ API Key de OpenAI tenga formato correcto (`sk-...`)
- ✅ API Key no sea el placeholder de ejemplo
- ✅ Entorno sea uno de: development, staging, production
- ✅ Log level sea válido

## 🧪 Pruebas

```bash
# Ejecutar todas las pruebas
pytest tests/ -v

# Con cobertura
pytest tests/ --cov=. --cov-report=html

# Solo pruebas unitarias
pytest tests/unit/ -v

# Solo pruebas de integración
pytest tests/integration/ -v
```

## 📦 Dependencias Principales

| Dependencia | Versión | Propósito |
|-------------|---------|-----------|
| `fastapi` | 0.109.2 | Framework web |
| `uvicorn` | 0.27.1 | Servidor ASGI |
| `pydantic` | 2.6.1 | Validación de datos |
| `openai` | 1.12.0 | Cliente GPT-4o Vision |
| `langchain` | 0.1.7 | Framework LLM |
| `chromadb` | 0.4.22 | Base de datos vectorial |
| `pytest` | 8.0.0 | Framework de testing |

## 🎯 Estado de Implementación

| Feature | Estado | Responsable |
|---------|--------|-------------|
| ✅ Estructura FastAPI | Completado | Dev 1 |
| ✅ Schemas Pydantic | Completado | Dev 1 |
| ✅ Endpoint /analyze (mock) | Completado | Dev 1 |
| ✅ CORS Configuration | Completado | Dev 1 |
| ✅ Health Check | Completado | Dev 1 |
| ⏳ Integración ChromaDB | Pendiente | Dev 2 |
| ⏳ Integración OpenAI | Pendiente | Dev 3 |
| ⏳ Pruebas Unitarias | Pendiente | Dev 4 |

## 🔄 Próximos Pasos

### Desarrollador 2 (Ingesta de Documentos)
1. Crear `services/document_ingestion.py`
2. Implementar carga del RETIE (Resolución 90708)
3. Vectorización con sentence-transformers
4. Persistencia en ChromaDB

### Desarrollador 3 (Lógica RAG)
1. Crear `services/rag_service.py`
2. Implementar consulta a ChromaDB (retrieval)
3. Crear `services/openai_service.py`
4. Integración con GPT-4o Vision
5. Reemplazar respuesta mock en `/analyze`

### Desarrollador 4 (Testing)
1. Crear `tests/test_schemas.py`
2. Crear `tests/test_endpoints.py`
3. Implementar fixtures para testing
4. Cobertura > 80%

## 📝 Convenciones de Código

- **Type Hints**: Obligatorio en todas las funciones
- **Docstrings**: Formato Google Style para todas las funciones públicas
- **Naming**: 
  - Variables/funciones: `snake_case`
  - Clases: `PascalCase`
  - Constantes: `UPPER_SNAKE_CASE`
- **Imports**: Ordenados según PEP 8 (stdlib, third-party, local)

## 🐛 Troubleshooting

### Error: "OPENAI_API_KEY not configured"

```bash
# Verificar que .env existe
ls ../.env

# Verificar contenido
cat ../.env | grep OPENAI_API_KEY

# Debe tener formato: OPENAI_API_KEY=sk-...
```

### Error: "Cannot connect to ChromaDB"

```bash
# Verificar que ChromaDB está running
docker-compose ps chromadb

# Reiniciar ChromaDB
docker-compose restart chromadb
```

### Error: "Module not found"

```bash
# Asegurarse de estar en el directorio backend/
cd backend

# Verificar que el entorno virtual está activado
which python  # Linux/macOS
where python  # Windows

# Reinstalar dependencias
pip install -r requirements.txt
```

## 📞 Soporte

Para problemas técnicos, consultar:
- [DEPLOYMENT.md](../DEPLOYMENT.md) - Guía de despliegue completa
- [ARCHITECTURE.md](../ARCHITECTURE.md) - Decisiones técnicas
- Logs del container: `docker-compose logs backend`

---

**Backend Team - Orientador RETIE** | Abril 2026

**Rev0.1**

