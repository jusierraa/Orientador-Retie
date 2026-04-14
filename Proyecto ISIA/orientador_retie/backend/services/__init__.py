"""
============================================================================
ORIENTADOR RETIE - Capa de Servicios de Aplicación
============================================================================
Descripción: Servicios de lógica de negocio que orquestan la infraestructura
             (RAG, IA, persistencia) para los controladores FastAPI.
Arquitectura: Application Layer de Clean Architecture
============================================================================
"""

from .retrieval_service import RetrievalService, get_retrieval_service
from .vision_service import VisionAnalyzer, get_vision_analyzer, encode_image_to_base64
from .orchestrator import RetieOrchestrator, get_orchestrator

__all__ = [
    "RetrievalService",
    "get_retrieval_service",
    "VisionAnalyzer",
    "get_vision_analyzer",
    "encode_image_to_base64",
    "RetieOrchestrator",
    "get_orchestrator",
]
