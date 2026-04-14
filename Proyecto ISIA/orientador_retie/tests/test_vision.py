"""
============================================================================
ORIENTADOR RETIE - Pruebas del Servicio de Visión
============================================================================
Descripción: Pruebas unitarias para vision_service.py.
             La API de OpenAI se reemplaza por mocks para no consumir
             créditos ni requerir conectividad durante CI/CD.

Estrategia de mocks:
  - openai.OpenAI  → MagicMock que simula client.chat.completions.create()
  - Archivos en disco → tmp_path de pytest (sin archivos reales del proyecto)

Cobertura:
  encode_image_to_base64
    ✓ bytes → cadena Base64 correcta
    ✓ ruta de archivo válida → codificación correcta
    ✓ ruta inexistente       → FileNotFoundError
    ✓ ruta es directorio     → ValueError

  _detect_mime_type
    ✓ .jpg / .jpeg → image/jpeg
    ✓ .png         → image/png
    ✓ .webp        → image/webp
    ✓ .gif         → image/gif
    ✓ extensión desconocida → image/jpeg (default)
    ✓ bytes input           → image/jpeg (default)

  VisionAnalyzer._build_messages
    ✓ estructura del payload (roles, tipos de contenido)
    ✓ URL data:mime;base64,<b64> correcta
    ✓ contexto adicional añadido al texto del usuario
    ✓ sin contexto adicional → sin texto extra

  VisionAnalyzer.get_visual_description
    ✓ llama a la API con el modelo correcto
    ✓ retorna el texto generado por el mock
    ✓ AuthenticationError → re-raise con mensaje útil
    ✓ APIConnectionError  → re-raise con mensaje útil
    ✓ BadRequestError     → re-raise con mensaje útil
    ✓ excepción genérica  → RuntimeError
============================================================================
"""

import base64
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch, PropertyMock

from openai import AuthenticationError, APIConnectionError, BadRequestError

# ---------------------------------------------------------------------------
# Imports del módulo bajo prueba
# ---------------------------------------------------------------------------
from services.vision_service import (
    VisionAnalyzer,
    encode_image_to_base64,
    _detect_mime_type,
)


# ============================================================================
# encode_image_to_base64
# ============================================================================

class TestEncodeImageToBase64:
    def test_bytes_input_returns_valid_base64(self, minimal_jpeg_bytes: bytes):
        result = encode_image_to_base64(minimal_jpeg_bytes)
        decoded = base64.b64decode(result)
        assert decoded == minimal_jpeg_bytes

    def test_bytes_input_is_ascii_string(self, minimal_jpeg_bytes: bytes):
        result = encode_image_to_base64(minimal_jpeg_bytes)
        assert isinstance(result, str)
        result.encode("ascii")  # No debe lanzar excepción

    def test_file_path_string_returns_valid_base64(self, jpeg_file: Path, minimal_jpeg_bytes: bytes):
        result = encode_image_to_base64(str(jpeg_file))
        assert base64.b64decode(result) == minimal_jpeg_bytes

    def test_file_path_object_returns_valid_base64(self, jpeg_file: Path, minimal_jpeg_bytes: bytes):
        result = encode_image_to_base64(jpeg_file)
        assert base64.b64decode(result) == minimal_jpeg_bytes

    def test_nonexistent_path_raises_file_not_found(self, tmp_path: Path):
        with pytest.raises(FileNotFoundError, match="Imagen no encontrada"):
            encode_image_to_base64(tmp_path / "no_existe.jpg")

    def test_directory_path_raises_value_error(self, tmp_path: Path):
        with pytest.raises(ValueError, match="no es un archivo"):
            encode_image_to_base64(tmp_path)

    def test_empty_bytes_produces_empty_base64(self):
        result = encode_image_to_base64(b"")
        assert result == ""

    def test_png_file_encodes_correctly(self, png_file: Path):
        original = png_file.read_bytes()
        result = encode_image_to_base64(png_file)
        assert base64.b64decode(result) == original


# ============================================================================
# _detect_mime_type
# ============================================================================

class TestDetectMimeType:
    @pytest.mark.parametrize("extension,expected", [
        (".jpg",  "image/jpeg"),
        (".jpeg", "image/jpeg"),
        (".png",  "image/png"),
        (".webp", "image/webp"),
        (".gif",  "image/gif"),
    ])
    def test_known_extensions(self, tmp_path: Path, extension: str, expected: str):
        fake_file = tmp_path / f"image{extension}"
        assert _detect_mime_type(str(fake_file)) == expected

    def test_unknown_extension_defaults_to_jpeg(self, tmp_path: Path):
        assert _detect_mime_type(str(tmp_path / "image.bmp")) == "image/jpeg"

    def test_bytes_input_defaults_to_jpeg(self, minimal_jpeg_bytes: bytes):
        assert _detect_mime_type(minimal_jpeg_bytes) == "image/jpeg"

    def test_uppercase_extension_lowercased_before_lookup(self, tmp_path: Path):
        # _detect_mime_type does .suffix.lower() → .PNG becomes .png → image/png
        assert _detect_mime_type(str(tmp_path / "image.PNG")) == "image/png"


# ============================================================================
# VisionAnalyzer._build_messages (método estático, testeable sin API)
# ============================================================================

class TestBuildMessages:
    def test_returns_two_messages(self):
        messages = VisionAnalyzer._build_messages("abc123", "image/jpeg", None)
        assert len(messages) == 2

    def test_first_message_is_system(self):
        messages = VisionAnalyzer._build_messages("abc123", "image/jpeg", None)
        assert messages[0]["role"] == "system"
        assert isinstance(messages[0]["content"], str)
        assert "RETIE" in messages[0]["content"]

    def test_second_message_is_user(self):
        messages = VisionAnalyzer._build_messages("abc123", "image/jpeg", None)
        assert messages[1]["role"] == "user"

    def test_user_content_has_image_url_and_text(self):
        messages = VisionAnalyzer._build_messages("abc123", "image/jpeg", None)
        user_content = messages[1]["content"]
        types = {item["type"] for item in user_content}
        assert types == {"image_url", "text"}

    def test_image_url_format(self):
        b64 = "YWJjMTIz"
        messages = VisionAnalyzer._build_messages(b64, "image/png", None)
        image_block = next(
            item for item in messages[1]["content"] if item["type"] == "image_url"
        )
        assert image_block["image_url"]["url"] == f"data:image/png;base64,{b64}"

    def test_image_url_detail_high(self):
        messages = VisionAnalyzer._build_messages("abc", "image/jpeg", None)
        image_block = next(
            item for item in messages[1]["content"] if item["type"] == "image_url"
        )
        assert image_block["image_url"]["detail"] == "high"

    def test_additional_context_included_in_text(self):
        messages = VisionAnalyzer._build_messages("abc", "image/jpeg", "Bodega industrial")
        text_block = next(
            item for item in messages[1]["content"] if item["type"] == "text"
        )
        assert "Bodega industrial" in text_block["text"]

    def test_no_context_text_has_no_extra_section(self):
        messages = VisionAnalyzer._build_messages("abc", "image/jpeg", None)
        text_block = next(
            item for item in messages[1]["content"] if item["type"] == "text"
        )
        assert "Contexto adicional" not in text_block["text"]


# ============================================================================
# VisionAnalyzer.get_visual_description (con mock de OpenAI)
# ============================================================================

class TestVisionAnalyzerGetVisualDescription:
    """Todos los tests parchean openai.OpenAI para no hacer llamadas reales."""

    def _make_mock_openai(self, return_text: str = "Descripción de prueba") -> MagicMock:
        """Construye un mock completo de openai.OpenAI con la estructura de respuesta."""
        mock_choice = MagicMock()
        mock_choice.message.content = return_text

        mock_usage = MagicMock()
        mock_usage.total_tokens = 42

        mock_response = MagicMock()
        mock_response.choices = [mock_choice]
        mock_response.usage = mock_usage

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response

        mock_openai_cls = MagicMock(return_value=mock_client)
        return mock_openai_cls, mock_client

    def test_returns_description_string(self, mock_settings, minimal_jpeg_bytes):
        mock_cls, _ = self._make_mock_openai("Panel eléctrico con cables expuestos.")
        with patch("services.vision_service.OpenAI", mock_cls):
            analyzer = VisionAnalyzer(settings=mock_settings)
            result = analyzer.get_visual_description(minimal_jpeg_bytes)
        assert result == "Panel eléctrico con cables expuestos."

    def test_calls_api_with_correct_model(self, mock_settings, minimal_jpeg_bytes):
        mock_cls, mock_client = self._make_mock_openai()
        with patch("services.vision_service.OpenAI", mock_cls):
            analyzer = VisionAnalyzer(settings=mock_settings)
            analyzer.get_visual_description(minimal_jpeg_bytes)
        call_kwargs = mock_client.chat.completions.create.call_args
        assert call_kwargs.kwargs["model"] == "gpt-4o"

    def test_passes_messages_to_api(self, mock_settings, minimal_jpeg_bytes):
        mock_cls, mock_client = self._make_mock_openai()
        with patch("services.vision_service.OpenAI", mock_cls):
            analyzer = VisionAnalyzer(settings=mock_settings)
            analyzer.get_visual_description(minimal_jpeg_bytes)
        messages = mock_client.chat.completions.create.call_args.kwargs["messages"]
        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert messages[1]["role"] == "user"

    def test_additional_context_forwarded(self, mock_settings, minimal_jpeg_bytes):
        mock_cls, mock_client = self._make_mock_openai()
        with patch("services.vision_service.OpenAI", mock_cls):
            analyzer = VisionAnalyzer(settings=mock_settings)
            analyzer.get_visual_description(minimal_jpeg_bytes, additional_context="Zona húmeda")
        messages = mock_client.chat.completions.create.call_args.kwargs["messages"]
        text_block = next(
            item for item in messages[1]["content"] if item["type"] == "text"
        )
        assert "Zona húmeda" in text_block["text"]

    def test_explicit_mime_type_used(self, mock_settings, minimal_jpeg_bytes):
        mock_cls, mock_client = self._make_mock_openai()
        with patch("services.vision_service.OpenAI", mock_cls):
            analyzer = VisionAnalyzer(settings=mock_settings)
            analyzer.get_visual_description(minimal_jpeg_bytes, mime_type="image/png")
        messages = mock_client.chat.completions.create.call_args.kwargs["messages"]
        image_block = next(
            item for item in messages[1]["content"] if item["type"] == "image_url"
        )
        assert image_block["image_url"]["url"].startswith("data:image/png;base64,")

    def test_empty_api_content_returns_empty_string(self, mock_settings, minimal_jpeg_bytes):
        mock_cls, mock_client = self._make_mock_openai(return_text=None)
        mock_client.chat.completions.create.return_value.choices[0].message.content = None
        with patch("services.vision_service.OpenAI", mock_cls):
            analyzer = VisionAnalyzer(settings=mock_settings)
            result = analyzer.get_visual_description(minimal_jpeg_bytes)
        assert result == ""

    # ── Manejo de errores ──────────────────────────────────────────────────

    def test_authentication_error_re_raised(self, mock_settings, minimal_jpeg_bytes):
        mock_cls, mock_client = self._make_mock_openai()
        auth_error = AuthenticationError(
            message="Invalid API Key",
            response=MagicMock(status_code=401),
            body={"error": {"message": "Invalid API Key"}},
        )
        mock_client.chat.completions.create.side_effect = auth_error
        with patch("services.vision_service.OpenAI", mock_cls):
            analyzer = VisionAnalyzer(settings=mock_settings)
            with pytest.raises(AuthenticationError):
                analyzer.get_visual_description(minimal_jpeg_bytes)

    def test_connection_error_re_raised(self, mock_settings, minimal_jpeg_bytes):
        mock_cls, mock_client = self._make_mock_openai()
        conn_error = APIConnectionError(request=MagicMock())
        mock_client.chat.completions.create.side_effect = conn_error
        with patch("services.vision_service.OpenAI", mock_cls):
            analyzer = VisionAnalyzer(settings=mock_settings)
            with pytest.raises(APIConnectionError):
                analyzer.get_visual_description(minimal_jpeg_bytes)

    def test_bad_request_error_re_raised(self, mock_settings, minimal_jpeg_bytes):
        mock_cls, mock_client = self._make_mock_openai()
        bad_req_error = BadRequestError(
            message="Invalid image",
            response=MagicMock(status_code=400),
            body={"error": {"message": "Invalid image"}},
        )
        mock_client.chat.completions.create.side_effect = bad_req_error
        with patch("services.vision_service.OpenAI", mock_cls):
            analyzer = VisionAnalyzer(settings=mock_settings)
            with pytest.raises(BadRequestError):
                analyzer.get_visual_description(minimal_jpeg_bytes)

    def test_generic_exception_wrapped_as_runtime_error(self, mock_settings, minimal_jpeg_bytes):
        mock_cls, mock_client = self._make_mock_openai()
        mock_client.chat.completions.create.side_effect = Exception("Fallo inesperado")
        with patch("services.vision_service.OpenAI", mock_cls):
            analyzer = VisionAnalyzer(settings=mock_settings)
            with pytest.raises(RuntimeError, match="Error inesperado"):
                analyzer.get_visual_description(minimal_jpeg_bytes)

    def test_file_not_found_propagates(self, mock_settings, tmp_path: Path):
        mock_cls, _ = self._make_mock_openai()
        with patch("services.vision_service.OpenAI", mock_cls):
            analyzer = VisionAnalyzer(settings=mock_settings)
            with pytest.raises(FileNotFoundError):
                analyzer.get_visual_description(tmp_path / "no_existe.jpg")
