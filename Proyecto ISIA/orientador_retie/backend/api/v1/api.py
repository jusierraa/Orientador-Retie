"""
============================================================================
ORIENTADOR RETIE - API Router Aggregator
============================================================================
Descripción: Agrega todos los routers de la API v1
Autor: Backend Development Team
Fecha: Abril 2026
Patrón: Composición de routers con prefijo versionado
============================================================================
"""

from fastapi import APIRouter
from api.v1.endpoints import orientador

# ============================================================================
# Router principal de la API v1
# ============================================================================

api_router = APIRouter()

# Incluir todos los routers de endpoints
api_router.include_router(
    orientador.router,
    # orientador.router ya define prefix="/analyze"; no se repite aquí
    tags=["Análisis RETIE"],
)

# TODO: Agregar más routers según se implementen
# api_router.include_router(admin.router, prefix="/admin", tags=["Administración"])
# api_router.include_router(reports.router, prefix="/reports", tags=["Reportes"])
