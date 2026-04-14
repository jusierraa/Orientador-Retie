"""
============================================================================
ORIENTADOR RETIE - Pruebas de Esquemas Pydantic
============================================================================
Descripción: Valida que los modelos de datos rechacen entradas inválidas y
             acepten entradas válidas con la semántica correcta.

Cobertura:
  - AnalysisRequest   → validaciones de campo y longitudes
  - ArticleReference  → campos requeridos
  - AnalysisResponse  → respuesta completa y campos opcionales
  - RetieFragment     → rangos de similitud y metadatos
  - RiskLevel         → enum y serialización
  - ErrorResponse     → modelo de error estándar
  - HealthResponse    → modelo de health check
============================================================================
"""

import pytest
from datetime import datetime
from pydantic import ValidationError

from schemas import (
    AnalysisRequest,
    AnalysisResponse,
    ArticleReference,
    ErrorResponse,
    HealthResponse,
    RetieFragment,
    RiskLevel,
)


# ============================================================================
# Fixtures de datos válidos
# ============================================================================

@pytest.fixture
def valid_article() -> dict:
    return {
        "article_number": "10.3.2",
        "article_title": "Protección contra contactos indirectos",
        "article_text": "Toda instalación eléctrica debe contar con protección diferencial.",
    }


@pytest.fixture
def valid_response(valid_article: dict) -> dict:
    return {
        "analysis_id": "550e8400-e29b-41d4-a716-446655440000",
        "risk_level": "medio",
        "technical_recommendation": "Instalar interruptor diferencial de 30mA según artículo 10.3.2.",
        "retie_article": valid_article,
        "findings": ["Falta protección diferencial", "Cableado sin identificación"],
        "confidence_score": 87.3,
        "timestamp": datetime.utcnow(),
    }


# ============================================================================
# RiskLevel
# ============================================================================

class TestRiskLevel:
    def test_values_defined(self):
        assert RiskLevel.BAJO   == "bajo"
        assert RiskLevel.MEDIO  == "medio"
        assert RiskLevel.ALTO   == "alto"
        assert RiskLevel.CRITICO == "critico"

    def test_enum_is_str_subclass(self):
        assert isinstance(RiskLevel.ALTO, str)

    def test_all_levels_count(self):
        assert len(RiskLevel) == 4


# ============================================================================
# AnalysisRequest
# ============================================================================

class TestAnalysisRequest:
    def test_valid_minimal(self):
        req = AnalysisRequest(description="Panel eléctrico residencial con breakers")
        assert req.image_name is None
        assert req.user_context is None

    def test_valid_full(self):
        req = AnalysisRequest(
            description="Tablero de distribución con cables expuestos y sin tierra",
            image_name="panel.jpg",
            user_context="Bodega industrial en Bogotá",
        )
        assert req.image_name == "panel.jpg"
        assert req.user_context == "Bodega industrial en Bogotá"

    def test_description_too_short_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            AnalysisRequest(description="corto")
        errors = exc_info.value.errors()
        assert any(e["loc"] == ("description",) for e in errors)

    def test_description_too_long_raises(self):
        with pytest.raises(ValidationError):
            AnalysisRequest(description="x" * 1001)

    def test_description_exact_min_length(self):
        req = AnalysisRequest(description="1234567890")  # exactamente 10 chars
        assert len(req.description) == 10

    def test_description_exact_max_length(self):
        req = AnalysisRequest(description="a" * 1000)
        assert len(req.description) == 1000

    def test_image_name_too_long_raises(self):
        with pytest.raises(ValidationError):
            AnalysisRequest(
                description="Descripción válida de la instalación",
                image_name="x" * 256,
            )

    def test_missing_description_raises(self):
        with pytest.raises(ValidationError):
            AnalysisRequest()

    def test_none_optional_fields_allowed(self):
        req = AnalysisRequest(
            description="Instalación eléctrica con panel y breakers visibles",
            image_name=None,
            user_context=None,
        )
        assert req.image_name is None
        assert req.user_context is None


# ============================================================================
# ArticleReference
# ============================================================================

class TestArticleReference:
    def test_valid(self, valid_article: dict):
        article = ArticleReference(**valid_article)
        assert article.article_number == "10.3.2"

    def test_missing_article_number_raises(self, valid_article: dict):
        data = {k: v for k, v in valid_article.items() if k != "article_number"}
        with pytest.raises(ValidationError):
            ArticleReference(**data)

    def test_missing_title_raises(self, valid_article: dict):
        data = {k: v for k, v in valid_article.items() if k != "article_title"}
        with pytest.raises(ValidationError):
            ArticleReference(**data)

    def test_article_text_too_long_raises(self, valid_article: dict):
        data = {**valid_article, "article_text": "x" * 2001}
        with pytest.raises(ValidationError):
            ArticleReference(**data)

    def test_article_text_max_length_ok(self, valid_article: dict):
        data = {**valid_article, "article_text": "a" * 2000}
        article = ArticleReference(**data)
        assert len(article.article_text) == 2000


# ============================================================================
# AnalysisResponse
# ============================================================================

class TestAnalysisResponse:
    def test_valid_full(self, valid_response: dict):
        resp = AnalysisResponse(**valid_response)
        assert resp.risk_level == RiskLevel.MEDIO
        assert resp.confidence_score == pytest.approx(87.3)

    def test_findings_optional(self, valid_response: dict):
        data = {**valid_response, "findings": None}
        resp = AnalysisResponse(**data)
        assert resp.findings is None

    def test_risk_level_enum_coercion(self, valid_response: dict):
        data = {**valid_response, "risk_level": "alto"}
        resp = AnalysisResponse(**data)
        assert resp.risk_level == RiskLevel.ALTO

    def test_invalid_risk_level_raises(self, valid_response: dict):
        data = {**valid_response, "risk_level": "extremo"}
        with pytest.raises(ValidationError):
            AnalysisResponse(**data)

    def test_confidence_below_zero_raises(self, valid_response: dict):
        data = {**valid_response, "confidence_score": -1.0}
        with pytest.raises(ValidationError):
            AnalysisResponse(**data)

    def test_confidence_above_100_raises(self, valid_response: dict):
        data = {**valid_response, "confidence_score": 100.1}
        with pytest.raises(ValidationError):
            AnalysisResponse(**data)

    def test_confidence_boundary_zero(self, valid_response: dict):
        data = {**valid_response, "confidence_score": 0.0}
        resp = AnalysisResponse(**data)
        assert resp.confidence_score == 0.0

    def test_confidence_boundary_100(self, valid_response: dict):
        data = {**valid_response, "confidence_score": 100.0}
        resp = AnalysisResponse(**data)
        assert resp.confidence_score == 100.0

    def test_technical_recommendation_too_short_raises(self, valid_response: dict):
        data = {**valid_response, "technical_recommendation": "corto"}
        with pytest.raises(ValidationError):
            AnalysisResponse(**data)

    def test_timestamp_default_set(self, valid_response: dict):
        data = {k: v for k, v in valid_response.items() if k != "timestamp"}
        resp = AnalysisResponse(**data)
        assert isinstance(resp.timestamp, datetime)

    def test_missing_analysis_id_raises(self, valid_response: dict):
        data = {k: v for k, v in valid_response.items() if k != "analysis_id"}
        with pytest.raises(ValidationError):
            AnalysisResponse(**data)


# ============================================================================
# RetieFragment
# ============================================================================

class TestRetieFragment:
    @pytest.fixture
    def valid_fragment(self) -> dict:
        return {
            "fragment_text": "Toda instalación eléctrica debe contar con puesta a tierra.",
            "page_number": 42,
            "similarity_score": 0.91,
            "chunk_index": 187,
        }

    def test_valid_minimal(self, valid_fragment: dict):
        frag = RetieFragment(**valid_fragment)
        assert frag.source_document == "RETIE.pdf"
        assert frag.regulation == "RETIE - Resolución 90708 de 2013"

    def test_similarity_score_below_zero_raises(self, valid_fragment: dict):
        data = {**valid_fragment, "similarity_score": -0.01}
        with pytest.raises(ValidationError):
            RetieFragment(**data)

    def test_similarity_score_above_one_raises(self, valid_fragment: dict):
        data = {**valid_fragment, "similarity_score": 1.01}
        with pytest.raises(ValidationError):
            RetieFragment(**data)

    def test_similarity_boundaries_ok(self, valid_fragment: dict):
        for score in (0.0, 1.0):
            frag = RetieFragment(**{**valid_fragment, "similarity_score": score})
            assert frag.similarity_score == score

    def test_page_number_below_one_raises(self, valid_fragment: dict):
        data = {**valid_fragment, "page_number": 0}
        with pytest.raises(ValidationError):
            RetieFragment(**data)

    def test_chunk_index_negative_raises(self, valid_fragment: dict):
        data = {**valid_fragment, "chunk_index": -1}
        with pytest.raises(ValidationError):
            RetieFragment(**data)

    def test_custom_source_document(self, valid_fragment: dict):
        data = {**valid_fragment, "source_document": "RETIE_2024.pdf"}
        frag = RetieFragment(**data)
        assert frag.source_document == "RETIE_2024.pdf"


# ============================================================================
# ErrorResponse
# ============================================================================

class TestErrorResponse:
    def test_valid_minimal(self):
        err = ErrorResponse(error_code="NOT_FOUND", message="Recurso no encontrado")
        assert err.detail is None

    def test_valid_with_detail(self):
        err = ErrorResponse(
            error_code="INVALID_IMAGE",
            message="La imagen no es válida",
            detail="Solo se aceptan JPG, PNG y WebP",
        )
        assert err.detail == "Solo se aceptan JPG, PNG y WebP"

    def test_missing_required_fields_raises(self):
        with pytest.raises(ValidationError):
            ErrorResponse(error_code="CODE_ONLY")


# ============================================================================
# HealthResponse
# ============================================================================

class TestHealthResponse:
    def test_valid(self):
        hr = HealthResponse(
            status="healthy",
            version="1.0.0",
            message="Orientador RETIE API is running",
        )
        assert hr.status == "healthy"

    def test_missing_field_raises(self):
        with pytest.raises(ValidationError):
            HealthResponse(status="healthy", version="1.0.0")
