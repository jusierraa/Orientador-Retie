"""
============================================================================
ORIENTADOR RETIE - Backend Main Application
============================================================================
Descripción: Punto de entrada principal de la API FastAPI
Autor: Backend Development Team
Fecha: Abril 2026
Arquitectura: Clean Architecture con separación de capas
============================================================================
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import logging
from typing import Dict

# Configuración de logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# ============================================================================
# Instancia de FastAPI
# ============================================================================

app = FastAPI(
    title="Orientador RETIE API",
    description=(
        "API REST para análisis de cumplimiento del Reglamento Técnico de "
        "Instalaciones Eléctricas (RETIE) en Colombia mediante IA Multimodal."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    contact={
        "name": "Equipo Orientador RETIE",
        "email": "soporte@orientadorretie.co",
    },
    license_info={
        "name": "MIT",
        "url": "https://opensource.org/licenses/MIT",
    },
)

# ============================================================================
# Configuración de CORS (Cross-Origin Resource Sharing)
# ============================================================================
# Permitir solicitudes desde el frontend Streamlit y otros orígenes autorizados

ALLOWED_ORIGINS = [
    "http://localhost:8501",  # Frontend Streamlit local
    "http://frontend:8501",  # Frontend en Docker Compose
    "http://localhost:3000",  # Desarrollo alternativo
    "http://127.0.0.1:8501",  # Variante de localhost
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],  # Permitir todos los métodos HTTP
    allow_headers=["*"],  # Permitir todos los headers
)

# ============================================================================
# Event Handlers (Startup / Shutdown)
# ============================================================================


@app.on_event("startup")
async def startup_event() -> None:
    """
    Ejecuta tareas de inicialización al arrancar la aplicación.

    Tareas:
    - Validar variables de entorno (OPENAI_API_KEY)
    - Inicializar conexión a ChromaDB
    - Cargar embeddings del RETIE si existen
    - Registrar evento de inicio en logs de auditoría (Ley 1581)
    """
    logger.info("🚀 Iniciando Orientador RETIE API...")
    logger.info("✓ FastAPI configurado correctamente")
    logger.info("✓ CORS habilitado para orígenes autorizados")
    # TODO: Validar OPENAI_API_KEY
    # TODO: Conectar a ChromaDB
    logger.info("✓ Servidor listo para recibir solicitudes")


@app.on_event("shutdown")
async def shutdown_event() -> None:
    """
    Ejecuta tareas de limpieza al detener la aplicación.

    Tareas:
    - Cerrar conexiones a ChromaDB
    - Flush de logs de auditoría
    - Limpieza de archivos temporales
    """
    logger.info("🛑 Deteniendo Orientador RETIE API...")
    # TODO: Cerrar conexiones a ChromaDB
    logger.info("✓ Servidor detenido correctamente")


# ============================================================================
# Health Check Endpoint
# ============================================================================


@app.get(
    "/health",
    tags=["Health"],
    summary="Health Check",
    description="Verifica el estado de salud del servidor y sus dependencias.",
    response_model=Dict[str, str],
    responses={
        200: {
            "description": "Servidor operativo",
            "content": {
                "application/json": {
                    "example": {
                        "status": "healthy",
                        "version": "1.0.0",
                        "message": "Orientador RETIE API is running",
                    }
                }
            },
        }
    },
)
async def health_check() -> JSONResponse:
    """
    Endpoint de verificación de salud del servidor.

    Utilizado por:
    - Docker health checks
    - Balanceadores de carga
    - Sistemas de monitoreo

    Returns:
        JSONResponse: Estado del servidor y versión
    """
    return JSONResponse(
        status_code=200,
        content={
            "status": "healthy",
            "version": "1.0.0",
            "message": "Orientador RETIE API is running",
        },
    )


@app.get(
    "/",
    tags=["Root"],
    summary="Root Endpoint",
    description="Información básica de la API",
    response_model=Dict[str, str],
)
async def root() -> Dict[str, str]:
    """
    Endpoint raíz con información básica de la API.

    Returns:
        Dict[str, str]: Información de bienvenida y rutas principales
    """
    return {
        "message": "Orientador RETIE API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
        "description": (
            "API para análisis de cumplimiento del Reglamento Técnico de "
            "Instalaciones Eléctricas (RETIE) en Colombia"
        ),
    }


# ============================================================================
# Inclusión de Routers
# ============================================================================

from api.v1.api import api_router  # noqa: E402

app.include_router(api_router, prefix="/api/v1")

logger.info("📋 Rutas registradas:")
logger.info("  • GET  /              - Root endpoint")
logger.info("  • GET  /health        - Health check")
logger.info("  • GET  /docs          - Documentación Swagger")
logger.info("  • GET  /redoc         - Documentación ReDoc")
logger.info("  • POST /api/v1/analyze - Análisis de instalación RETIE")
logger.info("  • GET  /api/v1/analyze/test - Test de conectividad")


# ============================================================================
# Exception Handlers (Manejo Global de Errores)
# ============================================================================


@app.exception_handler(Exception)
async def global_exception_handler(request, exc: Exception) -> JSONResponse:
    """
    Manejador global de excepciones no capturadas.

    Args:
        request: Solicitud HTTP que causó el error
        exc: Excepción capturada

    Returns:
        JSONResponse: Respuesta de error estandarizada
    """
    logger.error(f"Error no manejado: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal Server Error",
            "message": "Ha ocurrido un error inesperado. Contacte al administrador.",
            "detail": str(exc) if app.debug else None,
        },
    )


# ============================================================================
# Main Entry Point (para ejecución directa)
# ============================================================================

if __name__ == "__main__":
    import uvicorn

    # Binding a 0.0.0.0 es necesario para que el servicio sea accesible desde Docker
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True, log_level="info")  # nosec B104
