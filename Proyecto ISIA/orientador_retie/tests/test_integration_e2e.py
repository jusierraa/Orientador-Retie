"""
============================================================================
ORIENTADOR RETIE - Pruebas de Integración End-to-End (E2E)
============================================================================
Descripción: Validación del flujo completo desde la petición HTTP hasta la
             respuesta estructurada del orquestador, cubriendo todas las
             capas de la arquitectura: API → Servicios → Esquemas.

Cómo estas pruebas validan los requisitos funcionales de seguridad eléctrica
───────────────────────────────────────────────────────────────────────────
El Orientador RETIE tiene como requisito de negocio fundamental garantizar
que toda instalación eléctrica analizada reciba una recomendación técnica
con sustento explícito en el RETIE (Resolución 90708 de 2013). Estas pruebas
verifican ese requisito de extremo a extremo:

  1. Clasificación de riesgo (bajo / medio / alto / crítico): se comprueba
     que el sistema detecta correctamente los indicadores de peligro
     (cables expuestos, ausencia de puesta a tierra, sobrecalentamiento)
     y los traduce en un nivel de riesgo preciso, evitando tanto
     subestimar como sobreestimar peligros en instalaciones eléctricas.

  2. Cita normativa obligatoria: cada respuesta debe incluir una referencia
     concreta a un artículo del RETIE. La prueba ``TestPromptValidation``
     verifica el guardrail anti-alucinación que impide respuestas sin
     sustento normativo, un riesgo legal relevante en el contexto
     colombiano (posible responsabilidad civil según la Ley 19 de 1990).

  3. Integridad del pipeline RAG: las pruebas ``TestOrchestratorPipeline``
     validan que visión artificial → recuperación semántica → síntesis
     LLM funcionan de forma integrada, con manejo adecuado de timeouts
     y fallbacks cuando ChromaDB o la API de OpenAI no están disponibles.

  4. Validación de entrada: se verifica que el sistema rechaza descripciones
     malformadas antes de consumir tokens de OpenAI, protegiendo la
     integridad del pipeline y reduciendo costos operativos.

Estructura:
  • TestAPIEndpoints           — capa HTTP (router FastAPI + esquemas)
  • TestOrchestratorPipeline  — pipeline RAG completo (mocks de servicios)
  • TestRetrievalService      — servicio de recuperación semántica
  • TestVisionService         — utilidades de codificación de imágenes
  • TestSchemaValidation      — modelos Pydantic (DTOs de entrada/salida)
  • TestPromptValidation      — guardrails anti-alucinación del LLM
============================================================================
"""

import json
import uuid
from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


# ============================================================================
# Bloque 1 — Endpoints HTTP (API Layer Integration)
# ============================================================================

class TestAPIEndpoints:
    """
    Valida la capa de presentación: rutas registradas, validación de entrada
    Pydantic, formatos de respuesta y clasificación de riesgo mock.
    """

    def test_health_check_returns_healthy(self, client: TestClient):
        """GET /health debe retornar HTTP 200 con estado 'healthy'."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["version"] == "1.0.0"
        assert "message" in data

    def test_root_endpoint_returns_api_info(self, client: TestClient):
        """GET / debe retornar metadatos de la API."""
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "Orientador RETIE API" in data["message"]
        assert "version" in data
        assert "docs" in data

    def test_analyze_test_endpoint_is_operational(self, client: TestClient):
        """GET /api/v1/analyze/test debe confirmar que el router está activo."""
        response = client.get("/api/v1/analyze/test")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "operational"

    def test_swagger_docs_accessible(self, client: TestClient):
        """GET /docs debe retornar la interfaz Swagger UI (HTTP 200)."""
        response = client.get("/docs")
        assert response.status_code == 200

    # ------------------------------------------------------------------
    # Clasificación de riesgo (requisito de negocio central)
    # ------------------------------------------------------------------

    def test_analyze_default_description_returns_bajo_risk(self, client: TestClient):
        """
        Descripción sin palabras de alerta → nivel de riesgo 'bajo'.
        Instalaciones en buen estado no deben ser sobreclasificadas.
        """
        payload = {"description": "Panel eléctrico en buen estado, instalación reciente"}
        response = client.post("/api/v1/analyze", json=payload)
        assert response.status_code == 200
        assert response.json()["risk_level"] == "bajo"

    def test_analyze_critical_keywords_returns_critico_risk(self, client: TestClient):
        """
        'desprotegido', 'sobrecalentamiento' → nivel 'critico'.
        Peligros inminentes de electrocución o incendio deben escalarse.
        """
        payload = {
            "description": (
                "Instalación desprotegida con cable quemado y "
                "sobrecalentamiento visible en el tablero eléctrico"
            )
        }
        response = client.post("/api/v1/analyze", json=payload)
        assert response.status_code == 200
        assert response.json()["risk_level"] == "critico"

    def test_analyze_high_risk_keywords_returns_alto(self, client: TestClient):
        """
        'sin tierra' y 'cable expuesto' → nivel 'alto'.
        Ausencia de puesta a tierra es incumplimiento grave del Art. 15 RETIE.
        """
        payload = {
            "description": (
                "Tablero residencial sin tierra física y con cable expuesto "
                "en el circuito de iluminación del baño"
            )
        }
        response = client.post("/api/v1/analyze", json=payload)
        assert response.status_code == 200
        assert response.json()["risk_level"] == "alto"

    def test_analyze_medium_risk_keywords_returns_medio(self, client: TestClient):
        """
        'antiguo' y 'múltiple' → nivel 'medio'.
        Instalaciones obsoletas con incumplimientos menores deben marcarse.
        """
        payload = {
            "description": (
                "Panel eléctrico antiguo con múltiples circuitos sin "
                "identificación adecuada de conductores"
            )
        }
        response = client.post("/api/v1/analyze", json=payload)
        assert response.status_code == 200
        assert response.json()["risk_level"] == "medio"

    # ------------------------------------------------------------------
    # Estructura de la respuesta (contrato de la API)
    # ------------------------------------------------------------------

    def test_analyze_response_contains_retie_article_reference(self, client: TestClient):
        """
        Toda respuesta DEBE incluir referencia a artículo del RETIE.
        Requisito de negocio: el sistema no puede responder sin sustento
        normativo (Resolución 90708 de 2013).
        """
        payload = {"description": "Instalación eléctrica estándar para revisión técnica"}
        response = client.post("/api/v1/analyze", json=payload)
        assert response.status_code == 200
        article = response.json()["retie_article"]
        assert article["article_number"]
        assert article["article_title"]
        assert article["article_text"]

    def test_analyze_response_has_valid_uuid(self, client: TestClient):
        """El analysis_id debe ser un UUID v4 válido para trazabilidad."""
        payload = {"description": "Revisión de instalación eléctrica industrial básica"}
        response = client.post("/api/v1/analyze", json=payload)
        assert response.status_code == 200
        analysis_id = response.json()["analysis_id"]
        parsed = uuid.UUID(analysis_id)
        assert str(parsed) == analysis_id

    def test_analyze_confidence_score_in_valid_range(self, client: TestClient):
        """El confidence_score debe estar en [0.0, 100.0]."""
        payload = {"description": "Tablero de distribución con varios circuitos"}
        response = client.post("/api/v1/analyze", json=payload)
        assert response.status_code == 200
        score = response.json()["confidence_score"]
        assert 0.0 <= score <= 100.0

    def test_analyze_accepts_optional_fields(self, client: TestClient):
        """POST con image_name y user_context opcionales debe funcionar."""
        payload = {
            "description": "Panel eléctrico industrial con breakers de alta capacidad",
            "image_name": "panel_industrial_2026.jpg",
            "user_context": "Bodega en Zona Franca de Bogotá",
        }
        response = client.post("/api/v1/analyze", json=payload)
        assert response.status_code == 200
        assert response.json()["analysis_id"] is not None

    # ------------------------------------------------------------------
    # Validación de entrada (protección del pipeline)
    # ------------------------------------------------------------------

    def test_analyze_description_too_short_returns_422(self, client: TestClient):
        """Descripción < 10 caracteres → HTTP 422 (sin llamar a servicios externos)."""
        response = client.post("/api/v1/analyze", json={"description": "Corto"})
        assert response.status_code == 422

    def test_analyze_description_too_long_returns_422(self, client: TestClient):
        """Descripción > 1000 caracteres → HTTP 422."""
        response = client.post("/api/v1/analyze", json={"description": "x" * 1001})
        assert response.status_code == 422

    def test_analyze_missing_description_returns_422(self, client: TestClient):
        """Body sin campo 'description' requerido → HTTP 422."""
        response = client.post("/api/v1/analyze", json={})
        assert response.status_code == 422

    def test_analyze_findings_list_not_empty(self, client: TestClient):
        """La respuesta debe incluir al menos un hallazgo técnico."""
        payload = {"description": "Instalación eléctrica con varios elementos visibles"}
        response = client.post("/api/v1/analyze", json=payload)
        assert response.status_code == 200
        findings = response.json().get("findings")
        assert findings is not None
        assert len(findings) >= 1


# ============================================================================
# Bloque 2 — Pipeline del Orquestador (E2E Integration)
# ============================================================================

class TestOrchestratorPipeline:
    """
    Prueba de integración del pipeline RAG completo.

    Verifica la interacción entre RetieOrchestrator, VisionAnalyzer y
    RetrievalService usando mocks controlados para OpenAI y ChromaDB.
    Cada test cubre un escenario distinto del flujo de análisis.
    """

    def test_full_pipeline_produces_valid_analysis_response(
        self,
        test_settings,
        mock_vision_analyzer,
        mock_retrieval_service,
        sample_llm_json_response,
    ):
        """
        PRUEBA E2E PRINCIPAL: imagen → visión → RAG → síntesis → AnalysisResponse.

        Simula el flujo completo que ejecuta el sistema cuando el usuario
        envía una fotografía de instalación eléctrica para análisis RETIE.
        Todos los servicios externos (OpenAI, ChromaDB) están mockeados para
        garantizar reproducibilidad sin dependencias de red.
        """
        from services.orchestrator import RetieOrchestrator

        with patch("services.orchestrator.OpenAI") as mock_openai_cls:
            mock_client = MagicMock()
            mock_openai_cls.return_value = mock_client
            mock_completion = MagicMock()
            mock_completion.choices[0].message.content = sample_llm_json_response
            mock_completion.usage.total_tokens = 300
            mock_client.chat.completions.create.return_value = mock_completion

            orchestrator = RetieOrchestrator(
                vision_analyzer=mock_vision_analyzer,
                retrieval_service=mock_retrieval_service,
                settings=test_settings,
            )

            result = orchestrator.process_full_analysis(
                image_source=b"\xff\xd8\xff\xe0fake_jpeg_bytes",
                mime_type="image/jpeg",
                user_context="Vivienda residencial de dos pisos en Bogotá",
            )

        assert result.analysis_id is not None
        assert uuid.UUID(result.analysis_id)
        assert result.risk_level.value == "alto"
        assert "10.3.2" in result.retie_article.article_number
        assert result.confidence_score == 88.5
        assert result.findings is not None
        assert len(result.findings) == 3
        assert isinstance(result.timestamp, datetime)

    def test_pipeline_calls_vision_analyzer_with_image_bytes(
        self,
        test_settings,
        mock_vision_analyzer,
        mock_retrieval_service,
        sample_llm_json_response,
    ):
        """
        El orquestador debe llamar a VisionAnalyzer con los bytes exactos
        de la imagen recibida. Valida la integración API ↔ VisionService.
        """
        from services.orchestrator import RetieOrchestrator
        image_bytes = b"\xff\xd8\xff\xe0fake_image_data"

        with patch("services.orchestrator.OpenAI") as mock_openai_cls:
            mock_client = MagicMock()
            mock_openai_cls.return_value = mock_client
            mock_client.chat.completions.create.return_value.choices[
                0
            ].message.content = sample_llm_json_response
            mock_client.chat.completions.create.return_value.usage = None

            orchestrator = RetieOrchestrator(
                vision_analyzer=mock_vision_analyzer,
                retrieval_service=mock_retrieval_service,
                settings=test_settings,
            )
            orchestrator.process_full_analysis(image_source=image_bytes)

        mock_vision_analyzer.get_visual_description.assert_called_once_with(
            image_source=image_bytes,
            mime_type=None,
            additional_context=None,
        )

    def test_pipeline_passes_vision_output_to_retrieval_service(
        self,
        test_settings,
        mock_vision_analyzer,
        mock_retrieval_service,
        sample_llm_json_response,
    ):
        """
        La descripción visual debe pasarse al servicio RAG como query.
        Valida la integración VisionService ↔ RetrievalService.
        """
        from services.orchestrator import RetieOrchestrator

        with patch("services.orchestrator.OpenAI") as mock_openai_cls:
            mock_client = MagicMock()
            mock_openai_cls.return_value = mock_client
            mock_client.chat.completions.create.return_value.choices[
                0
            ].message.content = sample_llm_json_response
            mock_client.chat.completions.create.return_value.usage = None

            orchestrator = RetieOrchestrator(
                vision_analyzer=mock_vision_analyzer,
                retrieval_service=mock_retrieval_service,
                settings=test_settings,
            )
            orchestrator.process_full_analysis(image_source=b"bytes")

        expected_query = mock_vision_analyzer.get_visual_description.return_value
        mock_retrieval_service.find_relevant_fragments.assert_called_once_with(
            query_text=expected_query,
            top_k=3,
        )

    def test_pipeline_with_empty_fragments_uses_fallback_article(
        self,
        test_settings,
        mock_vision_analyzer,
        mock_retrieval_service,
        sample_llm_json_response,
    ):
        """
        Cuando ChromaDB no retorna fragmentos (base de conocimiento vacía),
        el pipeline debe completarse con el conocimiento general del RETIE.
        Valida resiliencia ante ChromaDB recién desplegado sin datos.
        """
        from services.orchestrator import RetieOrchestrator
        mock_retrieval_service.find_relevant_fragments.return_value = []

        with patch("services.orchestrator.OpenAI") as mock_openai_cls:
            mock_client = MagicMock()
            mock_openai_cls.return_value = mock_client
            mock_client.chat.completions.create.return_value.choices[
                0
            ].message.content = sample_llm_json_response
            mock_client.chat.completions.create.return_value.usage = None

            orchestrator = RetieOrchestrator(
                vision_analyzer=mock_vision_analyzer,
                retrieval_service=mock_retrieval_service,
                settings=test_settings,
            )
            result = orchestrator.process_full_analysis(image_source=b"bytes")

        assert result.risk_level is not None
        assert result.retie_article is not None
        assert result.retie_article.article_number  # no vacío

    def test_pipeline_normalizes_invalid_risk_level_to_medio(
        self,
        test_settings,
        mock_vision_analyzer,
        mock_retrieval_service,
    ):
        """
        Si el LLM retorna risk_level inválido, el orquestador usa 'medio'
        como fallback conservador (ante la duda, escalar el riesgo).
        """
        from services.orchestrator import RetieOrchestrator
        from schemas import RiskLevel

        invalid_response = json.dumps({
            "risk_level": "extremo_no_valido",
            "technical_recommendation": (
                "Según el Artículo 13 del RETIE se requiere corrección urgente "
                "en la instalación eléctrica analizada de forma inmediata."
            ),
            "article_number": "13.1",
            "article_title": "Requisitos de seguridad eléctrica",
            "article_text": "Según el Artículo 13 del RETIE...",
            "findings": ["Hallazgo de prueba de integración"],
            "confidence_score": 70.0,
        })

        with patch("services.orchestrator.OpenAI") as mock_openai_cls:
            mock_client = MagicMock()
            mock_openai_cls.return_value = mock_client
            mock_client.chat.completions.create.return_value.choices[
                0
            ].message.content = invalid_response
            mock_client.chat.completions.create.return_value.usage = None

            orchestrator = RetieOrchestrator(
                vision_analyzer=mock_vision_analyzer,
                retrieval_service=mock_retrieval_service,
                settings=test_settings,
            )
            result = orchestrator.process_full_analysis(image_source=b"bytes")

        assert result.risk_level == RiskLevel.MEDIO

    def test_pipeline_clamps_confidence_score_above_100(
        self,
        test_settings,
        mock_vision_analyzer,
        mock_retrieval_service,
    ):
        """
        Si el LLM devuelve confidence_score > 100, debe clampearse a 100.0.
        Protege el esquema de respuesta (campo con ge=0, le=100 en Pydantic).
        """
        from services.orchestrator import RetieOrchestrator

        out_of_range_response = json.dumps({
            "risk_level": "bajo",
            "technical_recommendation": (
                "Según el Artículo 37 del RETIE, la instalación cumple con los "
                "requisitos normativos vigentes para instalaciones residenciales."
            ),
            "article_number": "37.1",
            "article_title": "Certificado de conformidad",
            "article_text": "Según el Artículo 37 del RETIE...",
            "findings": [],
            "confidence_score": 999.0,  # fuera de rango
        })

        with patch("services.orchestrator.OpenAI") as mock_openai_cls:
            mock_client = MagicMock()
            mock_openai_cls.return_value = mock_client
            mock_client.chat.completions.create.return_value.choices[
                0
            ].message.content = out_of_range_response
            mock_client.chat.completions.create.return_value.usage = None

            orchestrator = RetieOrchestrator(
                vision_analyzer=mock_vision_analyzer,
                retrieval_service=mock_retrieval_service,
                settings=test_settings,
            )
            result = orchestrator.process_full_analysis(image_source=b"bytes")

        assert result.confidence_score <= 100.0

    def test_pipeline_raises_runtime_error_on_invalid_llm_json(
        self,
        test_settings,
        mock_vision_analyzer,
        mock_retrieval_service,
    ):
        """
        JSON malformado del LLM → RuntimeError con mensaje descriptivo.
        Valida que los errores de síntesis se comunican de forma clara.
        """
        from services.orchestrator import RetieOrchestrator

        with patch("services.orchestrator.OpenAI") as mock_openai_cls:
            mock_client = MagicMock()
            mock_openai_cls.return_value = mock_client
            mock_client.chat.completions.create.return_value.choices[
                0
            ].message.content = "{ json invalido sin cerrar"
            mock_client.chat.completions.create.return_value.usage = None

            orchestrator = RetieOrchestrator(
                vision_analyzer=mock_vision_analyzer,
                retrieval_service=mock_retrieval_service,
                settings=test_settings,
            )

            with pytest.raises(RuntimeError, match="no es JSON válido"):
                orchestrator.process_full_analysis(image_source=b"bytes")

    def test_pipeline_timeout_on_vision_raises_timeout_error(
        self,
        test_settings,
        mock_vision_analyzer,
        mock_retrieval_service,
    ):
        """
        Si el análisis visual excede el timeout, se lanza TimeoutError.
        Valida que el sistema no bloquea el servidor ante APIs lentas.
        """
        import time
        from services.orchestrator import RetieOrchestrator

        def slow_vision(*args, **kwargs):
            time.sleep(10)  # excede cualquier timeout razonable del test
            return "nunca llega aquí"

        mock_vision_analyzer.get_visual_description.side_effect = slow_vision

        orchestrator = RetieOrchestrator(
            vision_analyzer=mock_vision_analyzer,
            retrieval_service=mock_retrieval_service,
            settings=test_settings,
            vision_timeout=1,   # timeout corto para acelerar el test
            retrieval_timeout=15,
            synthesis_timeout=60,
        )

        with pytest.raises(TimeoutError, match="visión"):
            orchestrator.process_full_analysis(image_source=b"bytes")


# ============================================================================
# Bloque 3 — RetrievalService
# ============================================================================

class TestRetrievalService:
    """
    Valida la capa de recuperación semántica con un vector store mockeado.
    """

    def test_find_fragments_returns_typed_retie_fragment_list(
        self, sample_retie_fragment
    ):
        """find_relevant_fragments debe retornar List[RetieFragment] tipado."""
        from services.retrieval_service import RetrievalService
        from schemas import RetieFragment

        mock_store = MagicMock()
        mock_doc = MagicMock()
        mock_doc.page_content = sample_retie_fragment.fragment_text
        mock_doc.metadata = {
            "page": 41,            # 0-indexed → se convierte a página 42
            "similarity_score": 0.92,
            "source": "RETIE.pdf",
            "regulation": "RETIE - Resolución 90708 de 2013",
            "chunk_index": 187,
        }
        mock_store.similarity_search.return_value = [mock_doc]

        service = RetrievalService(vector_store=mock_store)
        fragments = service.find_relevant_fragments(
            query_text="cable expuesto sin protección diferencial en tablero",
            top_k=1,
        )

        assert len(fragments) == 1
        assert isinstance(fragments[0], RetieFragment)
        assert fragments[0].page_number == 42   # 0-indexed → 1-indexed
        assert fragments[0].similarity_score == 0.92

    def test_find_fragments_raises_on_empty_query(self):
        """Query vacía → ValueError: protege ChromaDB de consultas inútiles."""
        from services.retrieval_service import RetrievalService

        service = RetrievalService(vector_store=MagicMock())
        with pytest.raises(ValueError, match="no puede estar vacío"):
            service.find_relevant_fragments(query_text="", top_k=3)

    def test_find_fragments_raises_on_whitespace_query(self):
        """Query con solo espacios → ValueError."""
        from services.retrieval_service import RetrievalService

        service = RetrievalService(vector_store=MagicMock())
        with pytest.raises(ValueError, match="no puede estar vacío"):
            service.find_relevant_fragments(query_text="   ", top_k=3)

    def test_find_fragments_raises_on_invalid_top_k(self):
        """top_k < 1 → ValueError: al menos un fragmento es necesario."""
        from services.retrieval_service import RetrievalService

        service = RetrievalService(vector_store=MagicMock())
        with pytest.raises(ValueError, match="top_k debe ser al menos 1"):
            service.find_relevant_fragments(
                query_text="cable sin protección RETIE", top_k=0
            )

    def test_find_fragments_returns_empty_list_when_chroma_empty(self):
        """
        Si ChromaDB lanza ValueError (colección vacía), el servicio
        retorna lista vacía en lugar de propagar la excepción.
        Garantiza que el pipeline continúe incluso sin datos en el RAG.
        """
        from services.retrieval_service import RetrievalService

        mock_store = MagicMock()
        mock_store.similarity_search.side_effect = ValueError(
            "Collection 'retie_normativa' is empty"
        )

        service = RetrievalService(vector_store=mock_store)
        fragments = service.find_relevant_fragments(
            query_text="instalación eléctrica residencial Bogotá",
            top_k=3,
        )
        assert fragments == []


# ============================================================================
# Bloque 4 — VisionService (utilidades de codificación)
# ============================================================================

class TestVisionService:
    """
    Valida las funciones de codificación Base64 sin llamar a OpenAI API.
    """

    def test_encode_bytes_to_valid_base64(self):
        """encode_image_to_base64 debe producir Base64 decodificable."""
        import base64
        from services.vision_service import encode_image_to_base64

        jpeg_header = b"\xff\xd8\xff\xe0\x00\x10JFIF"
        result = encode_image_to_base64(jpeg_header)

        assert isinstance(result, str)
        assert base64.b64decode(result) == jpeg_header

    def test_encode_file_to_valid_base64(self, tmp_path):
        """encode_image_to_base64 con ruta de archivo debe leer y codificar."""
        import base64
        from services.vision_service import encode_image_to_base64

        content = b"fake png image content for integration testing"
        image_file = tmp_path / "test_panel.png"
        image_file.write_bytes(content)

        result = encode_image_to_base64(str(image_file))
        assert base64.b64decode(result) == content

    def test_encode_raises_file_not_found(self):
        """Ruta inexistente → FileNotFoundError claro para el usuario."""
        from services.vision_service import encode_image_to_base64

        with pytest.raises(FileNotFoundError, match="no encontrada"):
            encode_image_to_base64("/ruta/inexistente/imagen.jpg")

    def test_detect_mime_type_from_extensions(self):
        """_detect_mime_type debe inferir el MIME correcto por extensión."""
        from services.vision_service import _detect_mime_type

        assert _detect_mime_type("photo.jpg") == "image/jpeg"
        assert _detect_mime_type("photo.jpeg") == "image/jpeg"
        assert _detect_mime_type("diagram.png") == "image/png"
        assert _detect_mime_type("panel.webp") == "image/webp"

    def test_detect_mime_type_bytes_defaults_to_jpeg(self):
        """Para bytes sin nombre de archivo, el MIME por defecto es image/jpeg."""
        from services.vision_service import _detect_mime_type

        assert _detect_mime_type(b"raw_image_bytes") == "image/jpeg"


# ============================================================================
# Bloque 5 — Validación de Esquemas Pydantic
# ============================================================================

class TestSchemaValidation:
    """
    Verifica que los DTOs imponen correctamente las restricciones del negocio.
    Los esquemas son la primera línea de defensa antes de llamar a servicios.
    """

    def test_analysis_request_valid_minimal(self):
        """AnalysisRequest con solo 'description' debe construirse correctamente."""
        from schemas import AnalysisRequest

        req = AnalysisRequest(description="Instalación eléctrica residencial para revisión")
        assert req.description.startswith("Instalación")
        assert req.image_name is None
        assert req.user_context is None

    def test_analysis_request_valid_with_all_fields(self):
        """AnalysisRequest acepta todos los campos opcionales sin errores."""
        from schemas import AnalysisRequest

        req = AnalysisRequest(
            description="Panel eléctrico con breakers de alta capacidad industrial",
            image_name="panel_industrial_2026.jpg",
            user_context="Edificio de 5 pisos en Medellín",
        )
        assert req.image_name == "panel_industrial_2026.jpg"

    def test_analysis_request_rejects_too_short_description(self):
        """Descripción < 10 chars → ValidationError (protege el pipeline)."""
        from schemas import AnalysisRequest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            AnalysisRequest(description="Corto")

    def test_analysis_request_rejects_too_long_description(self):
        """Descripción > 1000 chars → ValidationError."""
        from schemas import AnalysisRequest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            AnalysisRequest(description="x" * 1001)

    def test_analysis_response_valid_construction(self):
        """AnalysisResponse debe construirse correctamente con todos los campos."""
        from schemas import AnalysisResponse, RiskLevel, ArticleReference

        article = ArticleReference(
            article_number="10.3.2",
            article_title="Protección contra contactos indirectos",
            article_text=(
                "Toda instalación eléctrica debe contar con protección diferencial "
                "de alta sensibilidad (≤30mA) según el Artículo 10.3.2 del RETIE."
            ),
        )
        response = AnalysisResponse(
            analysis_id=str(uuid.uuid4()),
            risk_level=RiskLevel.ALTO,
            technical_recommendation=(
                "Instalar protección diferencial según Art. 10.3.2 del RETIE."
            ),
            retie_article=article,
            findings=["Ausencia de diferencial", "Cable sin identificar"],
            confidence_score=88.5,
        )

        assert response.risk_level == RiskLevel.ALTO
        assert 0.0 <= response.confidence_score <= 100.0
        assert len(response.findings) == 2

    def test_retie_fragment_valid_construction(self):
        """RetieFragment con similarity_score entre 0 y 1 es válido."""
        from schemas import RetieFragment

        frag = RetieFragment(
            fragment_text="Texto del artículo RETIE recuperado por RAG.",
            page_number=10,
            similarity_score=0.85,
            chunk_index=5,
        )
        assert frag.page_number == 10
        assert 0.0 <= frag.similarity_score <= 1.0

    def test_retie_fragment_rejects_score_above_one(self):
        """similarity_score > 1.0 → ValidationError (rango coseno [0, 1])."""
        from schemas import RetieFragment
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            RetieFragment(
                fragment_text="Texto de prueba.",
                page_number=5,
                similarity_score=1.5,  # fuera de rango
                chunk_index=0,
            )

    def test_risk_level_enum_has_four_levels(self):
        """
        RiskLevel tiene exactamente los 4 niveles del RETIE:
        bajo, medio, alto, critico. El sistema no puede inventar niveles.
        """
        from schemas import RiskLevel

        assert RiskLevel.BAJO.value == "bajo"
        assert RiskLevel.MEDIO.value == "medio"
        assert RiskLevel.ALTO.value == "alto"
        assert RiskLevel.CRITICO.value == "critico"
        assert len(RiskLevel) == 4


# ============================================================================
# Bloque 6 — Guardrails anti-alucinación del prompt
# ============================================================================

class TestPromptValidation:
    """
    Valida que el sistema de guardrails impide que el LLM responda sin
    citar artículos del RETIE. Es la última línea de defensa antes de
    retornar una recomendación al usuario.

    Contexto legal: aconsejar maniobras eléctricas sin sustento normativo
    puede generar responsabilidad civil según la Ley 19 de 1990.
    """

    def test_validation_passes_with_concrete_article_number(self):
        """Respuesta con article_number concreto pasa la validación."""
        from prompts_config import validate_synthesis_output

        valid = json.dumps({
            "risk_level": "alto",
            "technical_recommendation": "Instalar protección diferencial.",
            "article_number": "10.3.2",
            "article_title": "Protección",
            "article_text": "Texto...",
            "findings": [],
            "confidence_score": 80.0,
        })
        validate_synthesis_output(valid)   # No debe lanzar excepción

    def test_validation_passes_with_citation_in_recommendation_text(self):
        """
        Respuesta sin article_number pero con 'Artículo X' en la
        recomendación pasa la validación (el patrón de cita basta).
        """
        from prompts_config import validate_synthesis_output

        with_citation = json.dumps({
            "risk_level": "medio",
            "technical_recommendation": (
                "Según el Artículo 13 del RETIE se requiere corrección inmediata."
            ),
            "article_number": "",  # vacío — la cita textual compensa
            "article_title": "",
            "article_text": "",
            "findings": [],
            "confidence_score": 75.0,
        })
        validate_synthesis_output(with_citation)   # No debe lanzar excepción

    def test_validation_raises_when_no_retie_citation_present(self):
        """
        Respuesta sin cita al RETIE (ni article_number ni patrón textual)
        → ValueError. Impide que alucinaciones lleguen al usuario.
        """
        from prompts_config import validate_synthesis_output

        without_citation = json.dumps({
            "risk_level": "bajo",
            "technical_recommendation": "La instalación parece estar bien.",
            "article_number": "",
            "article_title": "",
            "article_text": "",
            "findings": [],
            "confidence_score": 90.0,
        })

        with pytest.raises(ValueError, match="no contiene ninguna cita al RETIE"):
            validate_synthesis_output(without_citation)

    def test_validation_skips_invalid_json_without_raising(self):
        """
        JSON inválido no lanza ValueError en validate_synthesis_output;
        el error de parseo lo gestiona el orquestador en _parse_llm_response.
        """
        from prompts_config import validate_synthesis_output

        # No debe lanzar ValueError (el JSON malo se maneja en otro lugar)
        validate_synthesis_output("{ json invalido }")

    def test_validation_blocks_generic_article_number(self):
        """
        article_number genérico ('retie', 'n/a', '') sin patrón textual
        → ValueError. El sistema exige citas concretas.
        """
        from prompts_config import validate_synthesis_output

        with_generic_article = json.dumps({
            "risk_level": "bajo",
            "technical_recommendation": "Ver el reglamento general.",
            "article_number": "retie",    # valor genérico bloqueado
            "article_title": "General",
            "article_text": "Ver documentación.",
            "findings": [],
            "confidence_score": 60.0,
        })

        with pytest.raises(ValueError, match="no contiene ninguna cita al RETIE"):
            validate_synthesis_output(with_generic_article)
