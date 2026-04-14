"""
============================================================================
ORIENTADOR RETIE - Pydantic Schemas (Data Models)
============================================================================
Descripción: Modelos de datos para validación de requests/responses
Autor: Backend Development Team
Fecha: Abril 2026
Estándar: Pydantic V2 con type hints estrictos
============================================================================
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List
from datetime import datetime
from enum import Enum

# ============================================================================
# Enumeraciones
# ============================================================================


class RiskLevel(str, Enum):
    """
    Niveles de riesgo de cumplimiento RETIE.

    Atributos:
        BAJO: Instalación cumple con normativa sin riesgos significativos
        MEDIO: Instalación presenta incumplimientos menores
        ALTO: Instalación presenta riesgos graves o incumplimientos críticos
        CRITICO: Instalación representa peligro inminente
    """

    BAJO = "bajo"
    MEDIO = "medio"
    ALTO = "alto"
    CRITICO = "critico"


# ============================================================================
# Request Models (DTOs de entrada)
# ============================================================================


class AnalysisRequest(BaseModel):
    """
    Modelo de datos para solicitud de análisis de instalación eléctrica.

    Atributos:
        description: Descripción textual de la instalación a analizar
        image_name: Nombre del archivo de imagen cargado (opcional)
        user_context: Contexto adicional del usuario (opcional)

    Ejemplo:
        {
            "description": "Panel eléctrico residencial con múltiples breakers",
            "image_name": "panel_electrico_2024.jpg",
            "user_context": "Vivienda unifamiliar en Bogotá"
        }
    """

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "description": "Panel eléctrico residencial con breakers de diferentes capacidades",
                "image_name": "panel_residencial.jpg",
                "user_context": "Vivienda de 2 pisos en zona urbana",
            }
        }
    )

    description: str = Field(
        ...,
        min_length=10,
        max_length=1000,
        description="Descripción detallada de la instalación eléctrica a analizar",
        examples=["Panel eléctrico con breakers y cableado visible"],
    )

    image_name: Optional[str] = Field(
        default=None,
        max_length=255,
        description="Nombre del archivo de imagen de la instalación",
        examples=["instalacion_electrica.jpg"],
    )

    user_context: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Contexto adicional proporcionado por el usuario",
        examples=["Instalación en bodega industrial"],
    )


# ============================================================================
# Response Models (DTOs de salida)
# ============================================================================


class ArticleReference(BaseModel):
    """
    Referencia a un artículo específico del RETIE.

    Atributos:
        article_number: Número del artículo (ej: "10.3.2")
        article_title: Título del artículo
        article_text: Texto completo o extracto relevante
    """

    article_number: str = Field(
        ..., description="Número del artículo del RETIE", examples=["10.3.2", "15.4.1"]
    )

    article_title: str = Field(
        ...,
        description="Título del artículo",
        examples=["Puestas a tierra", "Protecciones contra sobretensiones"],
    )

    article_text: str = Field(
        ...,
        max_length=2000,
        description="Texto relevante del artículo",
        examples=["Toda instalación eléctrica cubierta por el presente reglamento..."],
    )


class AnalysisResponse(BaseModel):
    """
    Modelo de datos para respuesta de análisis de instalación eléctrica.

    Atributos:
        analysis_id: ID único del análisis realizado
        risk_level: Nivel de riesgo identificado (bajo, medio, alto, crítico)
        technical_recommendation: Recomendación técnica específica
        retie_article: Referencia al artículo del RETIE aplicable
        findings: Lista de hallazgos específicos (opcional)
        confidence_score: Nivel de confianza del análisis (0-100)
        timestamp: Fecha y hora del análisis

    Ejemplo:
        {
            "analysis_id": "uuid-1234",
            "risk_level": "medio",
            "technical_recommendation": "Instalar protección diferencial...",
            "retie_article": {...},
            "findings": ["Ausencia de protección diferencial", ...],
            "confidence_score": 85.5,
            "timestamp": "2026-04-12T10:30:00Z"
        }
    """

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "analysis_id": "550e8400-e29b-41d4-a716-446655440000",
                "risk_level": "medio",
                "technical_recommendation": (
                    "Se recomienda instalar interruptor diferencial de 30mA "
                    "según artículo 10.3.2 del RETIE"
                ),
                "retie_article": {
                    "article_number": "10.3.2",
                    "article_title": "Protección contra contactos indirectos",
                    "article_text": "Toda instalación debe contar con protección diferencial...",
                },
                "findings": [
                    "Ausencia de protección diferencial",
                    "Cableado sin identificación de colores",
                ],
                "confidence_score": 87.3,
                "timestamp": "2026-04-12T10:30:00Z",
            }
        }
    )

    analysis_id: str = Field(
        ...,
        description="Identificador único del análisis",
        examples=["550e8400-e29b-41d4-a716-446655440000"],
    )

    risk_level: RiskLevel = Field(
        ...,
        description="Nivel de riesgo identificado en la instalación",
        examples=["medio"],
    )

    technical_recommendation: str = Field(
        ...,
        min_length=20,
        max_length=2000,
        description="Recomendación técnica específica basada en RETIE",
        examples=["Instalar protección diferencial de 30mA según artículo 10.3.2"],
    )

    retie_article: ArticleReference = Field(
        ..., description="Referencia al artículo del RETIE aplicable"
    )

    findings: Optional[List[str]] = Field(
        default=None,
        description="Lista de hallazgos específicos identificados",
        examples=[["Falta de protección diferencial", "Cableado inadecuado"]],
    )

    confidence_score: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="Nivel de confianza del análisis (0-100)",
        examples=[85.5],
    )

    timestamp: datetime = Field(
        default_factory=datetime.utcnow, description="Fecha y hora del análisis (UTC)"
    )


# ============================================================================
# Error Models
# ============================================================================


class ErrorResponse(BaseModel):
    """
    Modelo estandarizado para respuestas de error.

    Atributos:
        error_code: Código de error interno
        message: Mensaje descriptivo del error
        detail: Detalles técnicos adicionales (opcional)
    """

    error_code: str = Field(
        ...,
        description="Código de error interno",
        examples=["INVALID_IMAGE", "API_KEY_MISSING"],
    )

    message: str = Field(
        ...,
        description="Mensaje descriptivo del error",
        examples=["La imagen proporcionada no es válida"],
    )

    detail: Optional[str] = Field(
        default=None,
        description="Detalles técnicos adicionales del error",
        examples=["El archivo debe ser JPG, PNG o WebP"],
    )


# ============================================================================
# RAG Retrieval Models
# ============================================================================


class RetieFragment(BaseModel):
    """
    Fragmento recuperado del reglamento RETIE mediante búsqueda semántica.

    Representa un chunk del PDF del RETIE que el motor RAG consideró
    relevante para un hallazgo del análisis visual. Incluye el texto
    original del reglamento y los metadatos de trazabilidad.

    Atributos:
        fragment_text:    Texto del fragmento recuperado del RETIE.
        page_number:      Página del PDF de origen (base 1, para mostrar al usuario).
        similarity_score: Similitud coseno con la consulta (0.0–1.0, mayor = más relevante).
        source_document:  Nombre del documento fuente (p.ej. "RETIE.pdf").
        regulation:       Identificación oficial del reglamento.
        chunk_index:      Índice interno del fragmento (para trazabilidad).
    """

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "fragment_text": (
                    "Toda instalación eléctrica debe contar con un sistema de "
                    "puesta a tierra con resistencia máxima de 25 ohmios..."
                ),
                "page_number": 42,
                "similarity_score": 0.9123,
                "source_document": "RETIE.pdf",
                "regulation": "RETIE - Resolución 90708 de 2013",
                "chunk_index": 187,
            }
        }
    )

    fragment_text: str = Field(
        ...,
        description="Texto del fragmento del reglamento RETIE recuperado",
    )

    page_number: int = Field(
        ...,
        ge=1,
        description="Número de página del PDF (base 1)",
    )

    similarity_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Puntuación de similitud coseno respecto a la consulta (0-1)",
    )

    source_document: str = Field(
        default="RETIE.pdf",
        description="Nombre del documento fuente",
    )

    regulation: str = Field(
        default="RETIE - Resolución 90708 de 2013",
        description="Identificación oficial del reglamento",
    )

    chunk_index: int = Field(
        ...,
        ge=0,
        description="Índice interno del fragmento para trazabilidad",
    )


# ============================================================================
# Health Check Models
# ============================================================================


class HealthResponse(BaseModel):
    """
    Modelo para respuesta del endpoint de health check.

    Atributos:
        status: Estado del servidor (healthy, degraded, unhealthy)
        version: Versión de la API
        message: Mensaje descriptivo
    """

    status: str = Field(..., description="Estado de salud del servidor", examples=["healthy"])

    version: str = Field(..., description="Versión de la API", examples=["1.0.0"])

    message: str = Field(
        ...,
        description="Mensaje descriptivo del estado",
        examples=["Orientador RETIE API is running"],
    )
