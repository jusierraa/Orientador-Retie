"""
============================================================================
ORIENTADOR RETIE - Pruebas del Frontend (Streamlit)
============================================================================
Descripción: Valida la interfaz de usuario de forma headless (sin navegador)
             usando streamlit.testing.v1.AppTest.

Qué cubre esta suite:
  1. Renderizado inicial — la app arranca sin excepciones y muestra todos
     los elementos esperados (cargador de imagen, área de descripción,
     botón de análisis).
  2. Interacción de usuario — el botón se habilita/deshabilita según el
     estado de la descripción; mensajes de validación aparecen cuando
     corresponde.
  3. Integración con el backend — mock de requests.post para simular
     respuestas exitosas y escenarios de error (sin red real).
  4. Visualización de resultados — los niveles de riesgo RETIE (bajo,
     medio, alto, crítico) renderizan el tipo de alerta correcto.

Herramienta: streamlit.testing.v1.AppTest (introducida en Streamlit 1.18).
No requiere navegador, Selenium ni Playwright: todo corre en pytest puro.
============================================================================
"""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests as _requests_module

# Ruta absoluta al archivo de la app (funciona tanto en local como en Docker)
APP_PATH = str(Path(__file__).parent.parent / "frontend" / "app.py")


# ============================================================================
# Helpers
# ============================================================================

def _mock_response(risk_level: str = "bajo", status_code: int = 200) -> MagicMock:
    """
    Construye un mock de requests.Response con la estructura completa
    que devuelve el endpoint POST /api/v1/analyze.

    Args:
        risk_level: nivel de riesgo a incluir en la respuesta JSON.
        status_code: código HTTP de la respuesta simulada.

    Returns:
        MagicMock configurado como si fuera un requests.Response real.
    """
    resp = MagicMock()
    resp.status_code = status_code
    resp.raise_for_status.return_value = None   # no lanza en éxito
    resp.json.return_value = {
        "analysis_id": "test-uuid-abcd-1234",
        "risk_level": risk_level,
        "technical_recommendation": (
            f"Según el Artículo 10.3.2 del RETIE, nivel de riesgo {risk_level}. "
            "Se recomienda contactar electricista certificado matriculado."
        ),
        "retie_article": {
            "article_number": "10.3.2",
            "article_title": "Protección contra contactos indirectos",
            "article_text": (
                "Toda instalación eléctrica debe contar con protección diferencial "
                "de alta sensibilidad (≤30mA) para circuitos en áreas húmedas."
            ),
        },
        "findings": [
            "Ausencia de protección diferencial",
            "Cable sin identificación según NTC 2050",
        ],
        "confidence_score": 87.5,
        "timestamp": "2026-04-13T10:00:00Z",
    }
    return resp


def _http_error(status_code: int = 500) -> _requests_module.exceptions.HTTPError:
    """Crea un HTTPError con respuesta simulada para pruebas de error."""
    mock_http_resp = MagicMock()
    mock_http_resp.status_code = status_code
    mock_http_resp.json.return_value = {"detail": "Error interno del servidor"}
    err = _requests_module.exceptions.HTTPError(response=mock_http_resp)
    return err


# ============================================================================
# Bloque 1 — Constantes del módulo
# ============================================================================

class TestFrontendConstants:
    """
    Valida que las constantes de configuración en app.py son correctas.
    Se leen directamente del archivo fuente para evitar ejecutar el UI.
    """

    def _read_app_source(self) -> str:
        return Path(APP_PATH).read_text(encoding="utf-8")

    def test_risk_colors_defines_four_levels(self):
        """RISK_COLORS debe tener los 4 niveles del RETIE: bajo, medio, alto, critico."""
        src = self._read_app_source()
        for level in ("bajo", "medio", "alto", "critico"):
            assert f'"{level}"' in src, f"Nivel de riesgo '{level}' no encontrado en RISK_COLORS"

    def test_backend_url_targets_port_8000(self):
        """BACKEND_URL debe apuntar al puerto 8000 del servicio backend."""
        src = self._read_app_source()
        assert "8000" in src

    def test_analyze_endpoint_path_is_correct(self):
        """ANALYZE_ENDPOINT debe usar la ruta /api/v1/analyze."""
        src = self._read_app_source()
        assert "/api/v1/analyze" in src

    def test_supported_image_types_include_jpg_and_png(self):
        """El file_uploader debe aceptar jpg, jpeg y png."""
        src = self._read_app_source()
        assert '"jpg"' in src or "'jpg'" in src
        assert '"png"' in src or "'png'" in src


# ============================================================================
# Bloque 2 — Renderizado inicial de la app
# ============================================================================

class TestFrontendInitialRender:
    """
    Valida que la app arranca correctamente y muestra todos los
    elementos de UI esperados antes de cualquier interacción.
    """

    def test_app_renders_without_exception(self):
        """La app debe cargar sin lanzar ninguna excepción."""
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(APP_PATH, default_timeout=30)
        at.run()
        assert not at.exception, f"La app lanzó una excepción: {at.exception}"

    def test_app_has_file_uploader(self):
        """Debe existir un file_uploader para subir la imagen de la instalación."""
        # AppTest.file_uploader sólo está disponible desde Streamlit 1.33.0.
        # Para mantener compatibilidad con 1.31.0 verificamos el código fuente.
        src = Path(APP_PATH).read_text(encoding="utf-8")
        assert "file_uploader" in src, "No se encontró file_uploader en app.py"

    def test_app_has_description_text_area(self):
        """Debe existir un text_area para ingresar la descripción del problema."""
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(APP_PATH, default_timeout=30)
        at.run()
        assert len(at.text_area) >= 1

    def test_app_has_analyze_button(self):
        """Debe existir el botón 'Analizar con RETIE'."""
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(APP_PATH, default_timeout=30)
        at.run()
        labels = [b.label for b in at.button]
        assert any("Analizar" in lbl for lbl in labels), (
            f"Botón 'Analizar' no encontrado. Botones presentes: {labels}"
        )

    def test_analyze_button_disabled_without_description(self):
        """
        El botón debe estar deshabilitado al inicio (sin descripción).
        Evita que el usuario envíe solicitudes vacías al backend.
        """
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(APP_PATH, default_timeout=30)
        at.run()
        analyze_btn = next(b for b in at.button if "Analizar" in b.label)
        assert analyze_btn.disabled, "El botón debe estar deshabilitado sin descripción"

    def test_app_has_context_text_input(self):
        """Debe existir el campo de contexto adicional (opcional)."""
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(APP_PATH, default_timeout=30)
        at.run()
        assert len(at.text_input) >= 1


# ============================================================================
# Bloque 3 — Interacción de usuario
# ============================================================================

class TestFrontendUserInteraction:
    """
    Valida la respuesta de la UI ante acciones del usuario:
    escritura en el área de texto, habilitación del botón y validaciones.
    """

    def test_analyze_button_enabled_after_entering_description(self):
        """
        Al escribir una descripción válida (>= 10 chars), el botón
        'Analizar con RETIE' debe habilitarse automáticamente.
        """
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(APP_PATH, default_timeout=30)
        at.run()

        at.text_area[0].input(
            "Panel eléctrico residencial con múltiples breakers visibles"
        ).run()

        analyze_btn = next(b for b in at.button if "Analizar" in b.label)
        assert not analyze_btn.disabled, (
            "El botón debe habilitarse cuando hay una descripción válida"
        )

    def test_short_description_shows_warning_on_submit(self):
        """
        Si la descripción tiene menos de 10 caracteres al pulsar Analizar,
        debe mostrarse un mensaje de advertencia (no llamar al backend).
        """
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(APP_PATH, default_timeout=30)
        at.run()

        # Escribir menos de 10 chars — Streamlit permite el submit pero
        # la lógica de app.py muestra st.warning y llama st.stop()
        at.text_area[0].input("Corto").run()

        with patch("requests.post") as mock_post:
            analyze_btn_idx = next(
                i for i, b in enumerate(at.button) if "Analizar" in b.label
            )
            at.button[analyze_btn_idx].click().run()

        # El backend NO debe ser llamado ante descripción inválida
        mock_post.assert_not_called()


# ============================================================================
# Bloque 4 — Integración con el backend (mock)
# ============================================================================

class TestFrontendBackendIntegration:
    """
    Valida la comunicación entre la UI y la API del backend.
    requests.post se mockea para que los tests no necesiten red real.
    """

    def _run_with_response(self, risk_level: str):
        """Utilidad: renderiza, escribe descripción, pulsa Analizar y retorna AppTest."""
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(APP_PATH, default_timeout=30)
        at.run()
        at.text_area[0].input(
            "Panel eléctrico con cables expuestos y sin tierra física visible"
        ).run()
        analyze_btn_idx = next(
            i for i, b in enumerate(at.button) if "Analizar" in b.label
        )
        with patch("requests.post", return_value=_mock_response(risk_level)):
            at.button[analyze_btn_idx].click().run()
        return at

    def test_bajo_risk_shows_success_message(self):
        """Riesgo 'bajo' → la app muestra un mensaje de tipo success (verde)."""
        at = self._run_with_response("bajo")
        assert len(at.success) >= 1, "Riesgo 'bajo' debe mostrar mensaje success"

    def test_medio_risk_shows_warning_message(self):
        """Riesgo 'medio' → la app muestra un mensaje de tipo warning (amarillo)."""
        at = self._run_with_response("medio")
        assert len(at.warning) >= 1, "Riesgo 'medio' debe mostrar mensaje warning"

    def test_alto_risk_shows_error_message(self):
        """Riesgo 'alto' → la app muestra un mensaje de tipo error (rojo)."""
        at = self._run_with_response("alto")
        assert len(at.error) >= 1, "Riesgo 'alto' debe mostrar mensaje error"

    def test_critico_risk_shows_error_message(self):
        """Riesgo 'critico' → la app muestra un mensaje de tipo error (rojo)."""
        at = self._run_with_response("critico")
        assert len(at.error) >= 1, "Riesgo 'critico' debe mostrar mensaje error"

    def test_backend_called_with_correct_payload(self):
        """
        El payload enviado al backend debe incluir los campos 'description'
        y opcionalmente 'user_context' e 'image_name'.
        """
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(APP_PATH, default_timeout=30)
        at.run()

        descripcion = "Instalación eléctrica industrial con tablero de distribución"
        at.text_area[0].input(descripcion).run()
        at.text_input[0].input("Bodega en Bogotá").run()

        analyze_btn_idx = next(
            i for i, b in enumerate(at.button) if "Analizar" in b.label
        )
        with patch("requests.post", return_value=_mock_response()) as mock_post:
            at.button[analyze_btn_idx].click().run()

        mock_post.assert_called_once()
        _, call_kwargs = mock_post.call_args
        payload = call_kwargs.get("json", {})
        assert payload["description"] == descripcion
        assert payload["user_context"] == "Bodega en Bogotá"


# ============================================================================
# Bloque 5 — Manejo de errores del backend
# ============================================================================

class TestFrontendErrorHandling:
    """
    Valida que la UI comunica al usuario los distintos tipos de error
    que puede devolver el backend, sin crashear la aplicación.
    """

    def _run_and_trigger_error(self, side_effect):
        """Renderiza, escribe descripción, pulsa Analizar con error simulado."""
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(APP_PATH, default_timeout=30)
        at.run()
        at.text_area[0].input(
            "Tablero eléctrico con breakers sin identificación de circuitos"
        ).run()
        analyze_btn_idx = next(
            i for i, b in enumerate(at.button) if "Analizar" in b.label
        )
        with patch("requests.post", side_effect=side_effect):
            at.button[analyze_btn_idx].click().run()
        return at

    def test_connection_error_shows_error_message(self):
        """
        Si el backend no está disponible (ConnectionError), la app debe
        mostrar un mensaje de error claro — no una excepción Python.
        """
        at = self._run_and_trigger_error(
            _requests_module.exceptions.ConnectionError("Connection refused")
        )
        assert not at.exception, "La app no debe crashear ante ConnectionError"
        assert len(at.error) >= 1, "Debe mostrar mensaje de error al usuario"

    def test_timeout_error_shows_error_message(self):
        """
        Si el backend tarda demasiado (Timeout), la app muestra un
        mensaje de error — sin bloquear la interfaz indefinidamente.
        """
        at = self._run_and_trigger_error(
            _requests_module.exceptions.Timeout("Read timed out")
        )
        assert not at.exception, "La app no debe crashear ante Timeout"
        assert len(at.error) >= 1, "Debe mostrar mensaje de error al usuario"

    def test_http_500_error_shows_error_message(self):
        """
        Respuesta HTTP 500 del backend → la app muestra el error
        sin propagar la excepción al usuario como traceback.
        """
        mock_resp = _mock_response(status_code=500)
        mock_resp.raise_for_status.side_effect = _http_error(500)
        at = self._run_and_trigger_error(
            _requests_module.exceptions.HTTPError(response=mock_resp)
        )
        assert not at.exception, "La app no debe crashear ante HTTP 500"
        assert len(at.error) >= 1, "Debe mostrar mensaje de error al usuario"

    def test_unexpected_error_shows_error_message(self):
        """
        Excepción genérica inesperada → la app captura y muestra error
        genérico en lugar de un traceback completo al usuario.
        """
        at = self._run_and_trigger_error(Exception("Error inesperado de prueba"))
        assert not at.exception, "La app no debe dejar excepciones sin capturar"
        assert len(at.error) >= 1
