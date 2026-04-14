"""
============================================================================
ORIENTADOR RETIE - Fixtures compartidas de Pytest
============================================================================
Descripción: Fixtures reutilizables para toda la suite de pruebas.
             Evita duplicación entre test_schemas, test_vision y
             test_data_processing.

Stubs de dependencias pesadas
------------------------------
chromadb y sentence_transformers se stubbizan con MagicMock ANTES de que
cualquier módulo del backend los importe. Esto permite probar la lógica
de negocio sin instalar dependencias de infraestructura (Rust, CUDA…)
que no se necesitan en CI para pruebas unitarias.
============================================================================
"""

import json
import os
import sys
import base64
import pytest
from unittest.mock import MagicMock, patch
from pathlib import Path

# ---------------------------------------------------------------------------
# Stubs de dependencias de infraestructura pesada
# Deben registrarse en sys.modules ANTES de cualquier import del backend.
# ---------------------------------------------------------------------------
def _make_package_mock() -> MagicMock:
    """
    Crea un MagicMock que también funciona como paquete.
    Cuando Python resuelve 'from pkg.sub import X', necesita que
    sys.modules['pkg.sub'] esté presente. Este helper registra el mock
    tanto en sys.modules como en el atributo del paquete padre.
    """
    return MagicMock(spec=[])   # spec=[] hace que getattr retorne MagicMock


_chromadb_mock = MagicMock()
_chromadb_config_mock = MagicMock()
_chromadb_config_mock.Settings = MagicMock()

_STUB_MODULES: dict = {
    "chromadb":                       _chromadb_mock,
    "chromadb.config":                _chromadb_config_mock,
    "chromadb.api":                   MagicMock(),
    "chromadb.api.models":            MagicMock(),
    "chromadb.api.models.Collection": MagicMock(),
    "sentence_transformers":          MagicMock(),
}
for _mod_name, _mod_mock in _STUB_MODULES.items():
    if _mod_name not in sys.modules:
        sys.modules[_mod_name] = _mod_mock


# ---------------------------------------------------------------------------
# Fixtures de imágenes
# ---------------------------------------------------------------------------

@pytest.fixture
def minimal_jpeg_bytes() -> bytes:
    """
    JPEG mínimo válido (imagen 1×1 píxel rojo) en bytes.

    Generado con: PIL.Image.new('RGB', (1,1), 'red') + BytesIO.
    Incluido inline para que los tests no dependan de archivos externos.
    """
    return (
        b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
        b"\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t"
        b"\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a"
        b"\x1f\x1e\x1d\x1a\x1c\x1c $.' \",#\x1c\x1c(7),01444\x1f'9=82<.342\x1e"
        b"\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00\xff\xc4\x00"
        b"\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00"
        b"\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xc4\x00"
        b"\xb5\x10\x00\x02\x01\x03\x03\x02\x04\x03\x05\x05\x04\x04\x00\x00"
        b"\x01}\x01\x02\x03\x00\x04\x11\x05\x12!1A\x06\x13Qa\x07\"q\x142"
        b"\x81\x91\xa1\x08#B\xb1\xc1\x15R\xd1\xf0$3br\x82\t\n\x16\x17\x18"
        b"\x19\x1a%&'()*456789:CDEFGHIJSTUVWXYZ"
        b"cdefghijstuvwxyz\x83\x84\x85\x86\x87\x88\x89\x8a\x92\x93\x94\x95"
        b"\x96\x97\x98\x99\x9a\xa2\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xb2\xb3"
        b"\xb4\xb5\xb6\xb7\xb8\xb9\xba\xc2\xc3\xc4\xc5\xc6\xc7\xc8\xc9\xca"
        b"\xd2\xd3\xd4\xd5\xd6\xd7\xd8\xd9\xda\xe1\xe2\xe3\xe4\xe5\xe6\xe7"
        b"\xe8\xe9\xea\xf1\xf2\xf3\xf4\xf5\xf6\xf7\xf8\xf9\xfa\xff\xda\x00"
        b"\x08\x01\x01\x00\x00?\x00\xfb\xd6P\x00\x00\x00\x1f\xff\xd9"
    )


@pytest.fixture
def jpeg_file(tmp_path: Path, minimal_jpeg_bytes: bytes) -> Path:
    """Archivo JPEG temporal escrito en disco para pruebas de ruta."""
    path = tmp_path / "test_image.jpg"
    path.write_bytes(minimal_jpeg_bytes)
    return path


@pytest.fixture
def png_file(tmp_path: Path) -> Path:
    """Archivo PNG mínimo válido (PNG 1×1 transparente) escrito en disco."""
    # Bytes de un PNG 1×1 blanco mínimo (sin librerías externas)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"                     # firma
        b"\x00\x00\x00\rIHDR"                     # chunk IHDR
        b"\x00\x00\x00\x01\x00\x00\x00\x01"       # 1×1 px
        b"\x08\x02\x00\x00\x00\x90wS\xde"         # 8-bit RGB, CRC
        b"\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N"  # IDAT
        b"\x00\x00\x00\x00IEND\xaeB`\x82"         # IEND
    )
    path = tmp_path / "test_image.png"
    path.write_bytes(png_bytes)
    return path


# ---------------------------------------------------------------------------
# Fixtures de Settings (mock)
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_settings() -> MagicMock:
    """Settings falsos para inicializar VisionAnalyzer sin variables de entorno."""
    settings = MagicMock()
    settings.openai_api_key = "sk-test-fake-key-for-unit-tests-only"
    return settings


# ---------------------------------------------------------------------------
# Fixtures de integración (usadas por test_integration_e2e.py)
# ---------------------------------------------------------------------------

@pytest.fixture
def test_settings() -> MagicMock:
    """Settings mock para el Orquestador sin necesidad de variables de entorno."""
    settings = MagicMock()
    settings.openai_api_key = "sk-test-fake-key-for-unit-tests-only"
    return settings


@pytest.fixture
def mock_vision_analyzer() -> MagicMock:
    """VisionAnalyzer mock que retorna una descripción técnica de instalación."""
    mock = MagicMock()
    mock.get_visual_description.return_value = (
        "Cable sin aislamiento visible en tablero eléctrico residencial. "
        "Ausencia de protección diferencial. Conductores sin identificación "
        "de colores según norma RETIE."
    )
    return mock


@pytest.fixture
def mock_retrieval_service() -> MagicMock:
    """RetrievalService mock que retorna fragmentos RETIE predefinidos."""
    from schemas import RetieFragment

    mock = MagicMock()
    mock.find_relevant_fragments.return_value = [
        RetieFragment(
            fragment_text=(
                "Toda instalación eléctrica debe contar con protección "
                "diferencial de alta sensibilidad (\u226430mA) según Art. 10.3.2 RETIE."
            ),
            page_number=42,
            similarity_score=0.93,
            source_document="RETIE.pdf",
            regulation="RETIE - Resolución 90708 de 2013",
            chunk_index=187,
        )
    ]
    return mock


@pytest.fixture
def sample_llm_json_response() -> str:
    """JSON de síntesis que devolvería GPT-4o en condiciones normales."""
    return json.dumps({
        "risk_level": "alto",
        "technical_recommendation": (
            "Según el Artículo 10.3.2 del RETIE, se requiere instalar "
            "protección diferencial de 30mA en todos los circuitos. "
            "El cableado sin aislamiento representa riesgo de electrocución."
        ),
        "article_number": "10.3.2",
        "article_title": "Protección contra contactos indirectos",
        "article_text": (
            "Toda instalación eléctrica debe contar con protección "
            "diferencial de alta sensibilidad (\u226430mA) para circuitos "
            "en áreas húmedas o con presencia de personas."
        ),
        "findings": [
            "Cable sin aislamiento visible en tablero",
            "Ausencia de protección diferencial de 30mA",
            "Conductores sin identificación de colores",
        ],
        "confidence_score": 88.5,
    })


@pytest.fixture
def sample_retie_fragment():
    """RetieFragment con datos representativos del reglamento RETIE."""
    from schemas import RetieFragment

    return RetieFragment(
        fragment_text=(
            "Toda instalación eléctrica cubierta por el presente reglamento "
            "debe contar con protección diferencial de alta sensibilidad "
            "(\u226430mA) según el Artículo 10.3.2 del RETIE."
        ),
        page_number=42,
        similarity_score=0.93,
        source_document="RETIE.pdf",
        regulation="RETIE - Resolución 90708 de 2013",
        chunk_index=187,
    )


@pytest.fixture
def client():
    """TestClient de FastAPI para pruebas de endpoints HTTP."""
    os.environ.setdefault("OPENAI_API_KEY", "sk-test-fake-key-for-unit-tests-only")
    from fastapi.testclient import TestClient
    from main import app

    with TestClient(app) as test_client:
        yield test_client
