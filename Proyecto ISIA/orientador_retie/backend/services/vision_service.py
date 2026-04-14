"""
============================================================================
ORIENTADOR RETIE - Servicio de Análisis Visual con GPT-4o
============================================================================
Descripción: Módulo de análisis de imágenes de instalaciones eléctricas
             mediante GPT-4o (multimodal). Codifica imágenes en Base64 y
             las envía a la API de OpenAI con un prompt RETIE especializado.

             Posición en la arquitectura (Clean Architecture):
               Controller (FastAPI)
                 ↓  llama a
               VisionAnalyzer          ← este módulo
                 ↓  delega en
               OpenAI API (GPT-4o)

Responsabilidad única (SRP):
  Este servicio SOLO describe visualmente una imagen. No clasifica riesgos,
  no consulta ChromaDB ni genera recomendaciones normativas. Esas
  responsabilidades pertenecen a otros servicios.

Autor: Backend Development Team
Fecha: Abril 2026

¿Por qué Base64?
  La API de OpenAI acepta imágenes de dos formas: URL pública o cadena
  Base64 incrustada en el payload JSON. Como las imágenes del usuario son
  archivos cargados localmente (no URLs públicas), Base64 es el estándar:
  convierte los bytes binarios de la imagen en texto ASCII que viaja dentro
  del JSON sin necesidad de hostear la imagen en un servidor externo. El
  costo es un ~33 % de aumento en tamaño, pero garantiza que la llamada
  a la API sea completamente autocontenida.

Patrones aplicados:
  - Service Layer: desacopla el controlador de la API de OpenAI.
  - Dependency Injection: el controlador recibe VisionAnalyzer vía Depends().
============================================================================
"""

import base64
import logging
from pathlib import Path
from typing import Union, Optional

from openai import OpenAI, APIConnectionError, AuthenticationError, BadRequestError
from fastapi import Depends

from config import Settings, get_settings_dependency

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constantes del módulo
# ---------------------------------------------------------------------------

# Modelo con capacidades de visión nativas. 'gpt-4o-vision-preview' fue
# deprecado por OpenAI; 'gpt-4o' incorpora visión de forma nativa.
_VISION_MODEL = "gpt-4o"

# Extensiones soportadas por la API de OpenAI Vision
_MIME_BY_EXTENSION: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
}

# Prompt de sistema especializado en RETIE
_RETIE_SYSTEM_PROMPT = (
    "Eres un inspector técnico experto en instalaciones eléctricas colombianas, "
    "especializado en el Reglamento Técnico de Instalaciones Eléctricas "
    "(RETIE - Resolución 90708 de 2013).\n\n"
    "Analiza la imagen de la instalación eléctrica proporcionada e identifica:\n\n"
    "1. COMPONENTES PRESENTES: tableros de distribución, breakers/interruptores, "
    "conductores/cables, tomas corrientes, empalmes, canaletas, tierra física, "
    "y cualquier otro elemento eléctrico visible.\n\n"
    "2. ESTADO TÉCNICO: describe la condición visible de cada componente "
    "(nuevo, deteriorado, oxidado, quemado, mal instalado, sin protección, etc.).\n\n"
    "3. POSIBLES INCUMPLIMIENTOS RETIE: señala elementos que puedan violar la "
    "normativa (cables expuestos, ausencia de puesta a tierra, identificación "
    "incorrecta de conductores, protecciones inadecuadas, empalmes sin caja, etc.).\n\n"
    "4. OBSERVACIONES DE SEGURIDAD: riesgos eléctricos evidentes "
    "(riesgo de cortocircuito, electrocución o incendio).\n\n"
    "Responde SIEMPRE en español técnico. Sé preciso y objetivo. "
    "Si un elemento no se ve con claridad, indícalo explícitamente. "
    "No hagas suposiciones: solo describe lo que es visible en la imagen."
)


# ============================================================================
# Función utilitaria: codificación Base64
# ============================================================================


def encode_image_to_base64(image_source: Union[str, bytes, Path]) -> str:
    """
    Codifica una imagen en Base64 para enviarla a la API de OpenAI.

    La API de OpenAI Vision requiere que las imágenes locales se representen
    como cadenas Base64 dentro del payload JSON. Esta función acepta tres
    formas de entrada para mayor flexibilidad:

    - ``bytes``: datos de imagen ya cargados en memoria (p.ej., desde
      ``UploadFile.read()`` en FastAPI).
    - ``str`` / ``Path``: ruta al archivo de imagen en el sistema de archivos.

    Args:
        image_source: Imagen como bytes, ruta string o Path.

    Returns:
        str: Cadena Base64 de la imagen (sin prefijo ``data:image/...``).

    Raises:
        FileNotFoundError: Si la ruta proporcionada no existe.
        ValueError: Si la ruta apunta a un directorio, no a un archivo.
        IOError: Si el archivo no puede leerse.
    """
    if isinstance(image_source, bytes):
        return base64.b64encode(image_source).decode("utf-8")

    image_path = Path(image_source)

    if not image_path.exists():
        raise FileNotFoundError(
            f"Imagen no encontrada en la ruta: {image_path}. "
            "Verifica que el archivo exista antes de llamar a VisionAnalyzer."
        )
    if not image_path.is_file():
        raise ValueError(
            f"La ruta proporcionada no es un archivo: {image_path}. "
            "Debe apuntar a un archivo de imagen (JPG, PNG, WebP o GIF)."
        )

    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def _detect_mime_type(image_source: Union[str, bytes, Path]) -> str:
    """
    Infiere el MIME type a partir de la extensión del archivo.

    Para imágenes recibidas como bytes (sin nombre de archivo), retorna
    ``image/jpeg`` como valor predeterminado seguro, ya que JPEG es el
    formato más común en fotografías de instalaciones eléctricas.

    Args:
        image_source: Imagen como bytes, ruta string o Path.

    Returns:
        str: MIME type (p.ej. ``"image/jpeg"``).
    """
    if isinstance(image_source, bytes):
        return "image/jpeg"

    extension = Path(image_source).suffix.lower()
    return _MIME_BY_EXTENSION.get(extension, "image/jpeg")


# ============================================================================
# Clase principal: VisionAnalyzer
# ============================================================================


class VisionAnalyzer:
    """
    Analiza imágenes de instalaciones eléctricas usando GPT-4o Vision.

    Configura el cliente de OpenAI a partir de las variables de entorno
    (a través de ``Settings``) y expone el método ``get_visual_description``
    para obtener una descripción técnica detallada de una imagen.

    La clase es stateless por diseño: no almacena imágenes ni resultados.
    Cada llamada a ``get_visual_description`` es independiente.

    Attributes:
        _client: Cliente de OpenAI inicializado con la API Key del entorno.
        _model:  Nombre del modelo de visión a usar.

    Example:
        >>> from config import get_settings
        >>> analyzer = VisionAnalyzer(settings=get_settings())
        >>> description = analyzer.get_visual_description(
        ...     image_source=b"<jpeg bytes>",
        ...     additional_context="Tablero de distribución en bodega industrial",
        ... )
        >>> print(description[:120])
    """

    def __init__(self, settings: Settings) -> None:
        """
        Inicializa VisionAnalyzer con la configuración del entorno.

        El cliente de OpenAI se crea una sola vez en la construcción del objeto.
        La API Key se lee de ``Settings.openai_api_key``, que a su vez la obtiene
        de la variable de entorno ``OPENAI_API_KEY`` (o del archivo ``.env``).

        Args:
            settings: Instancia de Settings con las variables de entorno.
        """
        self._client = OpenAI(api_key=settings.openai_api_key)
        self._model = _VISION_MODEL
        logger.info(f"VisionAnalyzer inicializado | modelo={self._model}")

    # -------------------------------------------------------------------------
    # API pública
    # -------------------------------------------------------------------------

    def get_visual_description(
        self,
        image_source: Union[str, bytes, Path],
        mime_type: Optional[str] = None,
        additional_context: Optional[str] = None,
    ) -> str:
        """
        Envía una imagen a GPT-4o y retorna una descripción técnica RETIE.

        Flujo interno:
          1. Detectar MIME type si no se proporciona.
          2. Codificar la imagen en Base64.
          3. Construir el payload de mensajes (sistema + usuario con imagen).
          4. Llamar a la API de OpenAI.
          5. Extraer y retornar el texto de la respuesta.

        Args:
            image_source: Imagen como bytes, ruta string o Path.
            mime_type: MIME type de la imagen (p.ej. ``"image/png"``).
                       Si es ``None``, se detecta automáticamente desde
                       la extensión del archivo o se usa ``image/jpeg``.
            additional_context: Texto opcional con contexto del usuario
                                 (p.ej. "tablero en edificio de 5 pisos").
                                 Se agrega al mensaje del usuario para
                                 orientar el análisis.

        Returns:
            str: Descripción técnica detallada de la instalación eléctrica
                 generada por GPT-4o, en español.

        Raises:
            FileNotFoundError: Si la ruta de imagen no existe.
            ValueError: Si el formato de imagen no es soportado.
            AuthenticationError: Si la API Key de OpenAI es inválida.
            APIConnectionError: Si no hay conectividad con la API de OpenAI.
            BadRequestError: Si la imagen está corrupta, es demasiado grande
                             (>20 MB) o tiene un formato rechazado por la API.
            RuntimeError: Para cualquier otro error inesperado de la API.
        """
        detected_mime = mime_type or _detect_mime_type(image_source)

        logger.info(f"Iniciando análisis visual | " f"modelo={self._model} | mime={detected_mime}")

        try:
            b64_image = encode_image_to_base64(image_source)
        except (FileNotFoundError, ValueError):
            raise
        except IOError as exc:
            raise IOError(f"No se pudo leer el archivo de imagen: {exc}") from exc

        messages = self._build_messages(b64_image, detected_mime, additional_context)

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=messages,
                max_tokens=1024,
            )
        except AuthenticationError as exc:
            logger.error("API Key de OpenAI inválida o expirada.")
            raise AuthenticationError(
                "La clave OPENAI_API_KEY es inválida o ha expirado. "
                "Verifica el archivo .env y regenera la clave en "
                "https://platform.openai.com/api-keys",
                response=exc.response,
                body=exc.body,
            ) from exc
        except APIConnectionError as exc:
            logger.error(f"Sin conexión a la API de OpenAI: {exc}")
            raise
        except BadRequestError as exc:
            logger.error(f"Imagen rechazada por la API de OpenAI: {exc}")
            raise BadRequestError(
                "La imagen fue rechazada por la API de OpenAI. "
                "Causas frecuentes: imagen corrupta, mayor a 20 MB, "
                "o formato no soportado (solo JPG, PNG, WebP, GIF).",
                response=exc.response,
                body=exc.body,
            ) from exc
        except Exception as exc:
            logger.error(f"Error inesperado al llamar a OpenAI Vision: {exc}")
            raise RuntimeError(f"Error inesperado durante el análisis visual: {exc}") from exc

        description = response.choices[0].message.content or ""

        logger.info(
            f"Análisis visual completado | "
            f"tokens_usados={response.usage.total_tokens if response.usage else 'N/A'} | "
            f"descripcion_chars={len(description)}"
        )

        return description

    # -------------------------------------------------------------------------
    # Métodos privados
    # -------------------------------------------------------------------------

    @staticmethod
    def _build_messages(
        b64_image: str,
        mime_type: str,
        additional_context: Optional[str],
    ) -> list:
        """
        Construye el array de mensajes para la API de OpenAI Chat Completions.

        El formato de imagen base64 para Vision es:
            {
                "type": "image_url",
                "image_url": {
                    "url": "data:<mime>;base64,<datos>"
                }
            }

        Args:
            b64_image:          Imagen codificada en Base64.
            mime_type:          MIME type de la imagen.
            additional_context: Texto contextual adicional del usuario.

        Returns:
            list: Array de mensajes en formato Chat Completions de OpenAI.
        """
        user_content = [
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:{mime_type};base64,{b64_image}",
                    "detail": "high",
                },
            },
            {
                "type": "text",
                "text": (
                    "Analiza esta imagen de una instalación eléctrica según el RETIE."
                    + (
                        f"\n\nContexto adicional: {additional_context}"
                        if additional_context
                        else ""
                    )
                ),
            },
        ]

        return [
            {"role": "system", "content": _RETIE_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ]


# ============================================================================
# Dependency Injection para FastAPI
# ============================================================================


def get_vision_analyzer(
    settings: Settings = Depends(get_settings_dependency),
) -> VisionAnalyzer:
    """
    Dependency injection de ``VisionAnalyzer`` para los controladores FastAPI.

    FastAPI llama esta función automáticamente al resolver
    ``Depends(get_vision_analyzer)`` en un endpoint.

    Args:
        settings: Configuración de la aplicación (inyectada por FastAPI).

    Returns:
        VisionAnalyzer: Instancia lista para analizar imágenes.

    Uso en un controlador:
        ```python
        from services import get_vision_analyzer, VisionAnalyzer
        from fastapi import Depends, UploadFile, File

        @router.post("/analyze-image")
        async def analyze_image(
            file: UploadFile = File(...),
            vision: VisionAnalyzer = Depends(get_vision_analyzer),
        ):
            image_bytes = await file.read()
            description = vision.get_visual_description(
                image_source=image_bytes,
                mime_type=file.content_type,
            )
            return {"description": description}
        ```
    """
    return VisionAnalyzer(settings=settings)
