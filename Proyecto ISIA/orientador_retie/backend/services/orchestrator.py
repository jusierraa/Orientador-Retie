"""
============================================================================
ORIENTADOR RETIE - Orquestador Principal del Pipeline RAG
============================================================================
Descripción: Coordina el flujo completo: visión artificial → recuperación
             semántica → síntesis normativa. Une VisionAnalyzer con
             RetrievalService y genera la recomendación técnica final
             mediante GPT-4o con contexto RETIE enriquecido.

             Posición en la arquitectura (Clean Architecture):
               Controller (FastAPI)
                 ↓  llama a
               RetieOrchestrator          ← este módulo
                 ↓  delega en
               VisionAnalyzer  +  RetrievalService  +  OpenAI (GPT-4o)

Responsabilidad única (SRP):
  Este orquestador SOLO coordina el pipeline. No analiza imágenes,
  no consulta ChromaDB directamente, no define esquemas de datos.
  Cada una de esas responsabilidades vive en su propio módulo.

Autor: Backend Development Team
Fecha: Abril 2026

Patrones aplicados:
  - Orchestrator Pattern: coordina múltiples servicios sin acoplarse a ellos.
  - Dependency Injection: vision_analyzer y retrieval_service se inyectan
    en el constructor, lo que permite sustituirlos por mocks en tests.
  - Timeout via ThreadPoolExecutor: las llamadas síncronas a OpenAI/ChromaDB
    se ejecutan en un hilo separado con timeout configurable, evitando que
    un servicio externo lento bloquee el servidor indefinidamente.
============================================================================
"""

import json
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

from fastapi import Depends
from openai import OpenAI

from config import Settings, get_settings_dependency
from prompts_config import PROMPTS_CONFIG, validate_synthesis_output
from schemas import (
    AnalysisResponse,
    ArticleReference,
    RetieFragment,
    RiskLevel,
)
from services.retrieval_service import RetrievalService, get_retrieval_service
from services.vision_service import VisionAnalyzer, get_vision_analyzer

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constantes del módulo
# ---------------------------------------------------------------------------

_SYNTHESIS_MODEL = PROMPTS_CONFIG["synthesis_model"]

# Tiempo máximo (segundos) para cada paso del pipeline
_DEFAULT_VISION_TIMEOUT = PROMPTS_CONFIG["vision_timeout"]
_DEFAULT_RETRIEVAL_TIMEOUT = PROMPTS_CONFIG["retrieval_timeout"]
_DEFAULT_SYNTHESIS_TIMEOUT = PROMPTS_CONFIG["synthesis_timeout"]


# ============================================================================
# Clase principal: RetieOrchestrator
# ============================================================================


class RetieOrchestrator:
    """
    Orquestador del pipeline RAG para análisis de instalaciones eléctricas.

    Coordina tres pasos:
      1. ``VisionAnalyzer`` describe la imagen técnicamente (GPT-4o Vision).
      2. ``RetrievalService`` recupera fragmentos del RETIE relevantes (ChromaDB).
      3. GPT-4o sintetiza descripción + norma → recomendación técnica estructurada.

    La clase es stateless entre solicitudes: no almacena resultados intermedios.
    Cada llamada a ``process_full_analysis`` es completamente independiente.

    Attributes:
        _vision:    Servicio de análisis visual (inyectado).
        _retrieval: Servicio de recuperación RAG (inyectado).
        _client:    Cliente OpenAI para la síntesis final.
        _vision_timeout:    Timeout en segundos para el paso de visión.
        _retrieval_timeout: Timeout en segundos para el paso de recuperación.
        _synthesis_timeout: Timeout en segundos para la síntesis final.

    Example:
        >>> orchestrator = RetieOrchestrator(
        ...     vision_analyzer=VisionAnalyzer(settings),
        ...     retrieval_service=RetrievalService(vector_store),
        ...     settings=settings,
        ... )
        >>> result = orchestrator.process_full_analysis(image_source=image_bytes)
        >>> print(result.risk_level, result.technical_recommendation[:80])
    """

    def __init__(
        self,
        vision_analyzer: VisionAnalyzer,
        retrieval_service: RetrievalService,
        settings: Settings,
        vision_timeout: int = _DEFAULT_VISION_TIMEOUT,
        retrieval_timeout: int = _DEFAULT_RETRIEVAL_TIMEOUT,
        synthesis_timeout: int = _DEFAULT_SYNTHESIS_TIMEOUT,
    ) -> None:
        """
        Inicializa el orquestador con los servicios inyectados.

        Args:
            vision_analyzer:   Instancia de VisionAnalyzer para análisis visual.
            retrieval_service: Instancia de RetrievalService para búsqueda RAG.
            settings:          Configuración de la aplicación (API keys, etc.).
            vision_timeout:    Segundos máximos para el paso de visión.
            retrieval_timeout: Segundos máximos para el paso de recuperación.
            synthesis_timeout: Segundos máximos para la síntesis final.
        """
        self._vision = vision_analyzer
        self._retrieval = retrieval_service
        self._client = OpenAI(api_key=settings.openai_api_key)
        self._vision_timeout = vision_timeout
        self._retrieval_timeout = retrieval_timeout
        self._synthesis_timeout = synthesis_timeout

        logger.info(
            "RetieOrchestrator inicializado | "
            f"vision_timeout={vision_timeout}s | "
            f"retrieval_timeout={retrieval_timeout}s | "
            f"synthesis_timeout={synthesis_timeout}s"
        )

    # -------------------------------------------------------------------------
    # API pública
    # -------------------------------------------------------------------------

    def process_full_analysis(
        self,
        image_source: Union[str, bytes, Path],
        mime_type: Optional[str] = None,
        user_context: Optional[str] = None,
        top_k: int = 3,
    ) -> AnalysisResponse:
        """
        Ejecuta el pipeline completo de análisis RAG sobre una imagen.

        Flujo:
          1. Llamar a VisionAnalyzer con la imagen → descripción técnica.
          2. Llamar a RetrievalService con la descripción → fragmentos RETIE.
          3. Construir prompt combinado (descripción + fragmentos).
          4. Llamar a GPT-4o para síntesis → JSON estructurado.
          5. Parsear JSON y retornar AnalysisResponse.

        Cada paso se ejecuta con timeout configurado en el constructor.
        Si un paso supera su timeout, se lanza ``TimeoutError``.

        Args:
            image_source: Imagen como bytes, ruta string o Path.
            mime_type:    MIME type de la imagen. Si es None, se detecta
                          automáticamente desde la extensión.
            user_context: Texto contextual adicional del usuario.
            top_k:        Número de fragmentos RETIE a recuperar. Default 3.

        Returns:
            AnalysisResponse: Objeto estructurado con el análisis completo.

        Raises:
            TimeoutError:   Si algún paso del pipeline supera su timeout.
            RuntimeError:   Si la respuesta del LLM no es JSON válido o le
                            faltan campos requeridos.
            ValueError:     Si los parámetros de entrada son inválidos.
        """
        analysis_id = str(uuid.uuid4())
        logger.info(f"[{analysis_id}] Iniciando pipeline RAG completo")

        # ------------------------------------------------------------------
        # Paso 1: Análisis visual
        # ------------------------------------------------------------------
        visual_description = self._run_with_timeout(
            fn=lambda: self._vision.get_visual_description(
                image_source=image_source,
                mime_type=mime_type,
                additional_context=user_context,
            ),
            timeout=self._vision_timeout,
            step_name="visión",
        )
        logger.info(
            f"[{analysis_id}] Paso 1 completado | " f"descripcion_chars={len(visual_description)}"
        )

        # ------------------------------------------------------------------
        # Paso 2: Recuperación semántica de fragmentos RETIE
        # ------------------------------------------------------------------
        fragments: List[RetieFragment] = self._run_with_timeout(
            fn=lambda: self._retrieval.find_relevant_fragments(
                query_text=visual_description,
                top_k=top_k,
            ),
            timeout=self._retrieval_timeout,
            step_name="recuperación RAG",
        )
        logger.info(
            f"[{analysis_id}] Paso 2 completado | " f"fragmentos_recuperados={len(fragments)}"
        )

        # ------------------------------------------------------------------
        # Paso 3: Construcción del prompt final
        # ------------------------------------------------------------------
        final_prompt = self._build_synthesis_prompt(
            visual_description=visual_description,
            fragments=fragments,
            user_context=user_context,
        )

        # ------------------------------------------------------------------
        # Paso 4: Síntesis con GPT-4o
        # ------------------------------------------------------------------
        raw_json = self._run_with_timeout(
            fn=lambda: self._call_synthesis_llm(final_prompt),
            timeout=self._synthesis_timeout,
            step_name="síntesis LLM",
        )
        logger.info(f"[{analysis_id}] Paso 4 completado | json_chars={len(raw_json)}")

        # ------------------------------------------------------------------
        # Paso 5: Parsear respuesta y construir AnalysisResponse
        # ------------------------------------------------------------------
        response = self._parse_llm_response(
            raw_json=raw_json,
            analysis_id=analysis_id,
            fragments=fragments,
        )

        logger.info(
            f"[{analysis_id}] Pipeline completado | "
            f"risk_level={response.risk_level} | "
            f"confidence={response.confidence_score}"
        )
        return response

    # -------------------------------------------------------------------------
    # Métodos privados: lógica del pipeline
    # -------------------------------------------------------------------------

    @staticmethod
    def _build_synthesis_prompt(
        visual_description: str,
        fragments: List[RetieFragment],
        user_context: Optional[str],
    ) -> str:
        """
        Construye el prompt de usuario para la síntesis final.

        Combina la descripción visual con los fragmentos RETIE recuperados
        para que GPT-4o genere una recomendación técnica citando la norma.

        Args:
            visual_description: Descripción técnica obtenida del VisionAnalyzer.
            fragments:          Fragmentos del RETIE recuperados por el RAG.
            user_context:       Contexto adicional proporcionado por el usuario.

        Returns:
            str: Prompt de usuario listo para enviar a la API de OpenAI.
        """
        context_block = f"\n## Contexto del Usuario\n{user_context}" if user_context else ""

        if fragments:
            fragments_block = "\n\n".join(
                f"### Fragmento {i + 1} "
                f"(Página {f.page_number} | Similitud: {f.similarity_score:.3f})\n"
                f"{f.fragment_text}"
                for i, f in enumerate(fragments)
            )
        else:
            fragments_block = (
                "No se encontraron fragmentos en la base de conocimiento. "
                "Basa tu análisis en el conocimiento general del RETIE."
            )

        return (
            f"## Descripción Visual de la Instalación Eléctrica{context_block}\n\n"
            f"{visual_description}\n\n"
            f"## Fragmentos del RETIE Recuperados\n\n"
            f"{fragments_block}\n\n"
            "Genera el informe técnico en formato JSON según las instrucciones del sistema."
        )

    def _call_synthesis_llm(self, user_prompt: str) -> str:
        """
        Llama a GPT-4o con el prompt de síntesis y retorna el JSON raw.

        Usa ``response_format={"type": "json_object"}`` para garantizar que
        la respuesta sea JSON válido sin texto adicional alrededor.

        Args:
            user_prompt: Prompt de usuario con descripción + fragmentos RETIE.

        Returns:
            str: Respuesta JSON como string sin parsear.

        Raises:
            RuntimeError: Si la API de OpenAI devuelve una respuesta vacía.
        """
        response = self._client.chat.completions.create(
            model=_SYNTHESIS_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": PROMPTS_CONFIG["synthesis_system_prompt"],
                },
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
            max_tokens=PROMPTS_CONFIG["synthesis_max_tokens"],
            temperature=PROMPTS_CONFIG["synthesis_temperature"],
        )

        raw = response.choices[0].message.content or ""
        if not raw.strip():
            raise RuntimeError(
                "GPT-4o devolvió una respuesta vacía durante la síntesis. "
                "Reintenta la solicitud."
            )

        logger.debug(
            f"Síntesis LLM | tokens={response.usage.total_tokens if response.usage else 'N/A'}"
        )

        # Guardia de calidad: la respuesta debe citar al menos un artículo del RETIE
        validate_synthesis_output(raw)

        return raw

    def _parse_llm_response(
        self,
        raw_json: str,
        analysis_id: str,
        fragments: List[RetieFragment],
    ) -> AnalysisResponse:
        """
        Parsea el JSON del LLM y construye un AnalysisResponse validado.

        Si el JSON tiene campos faltantes o valores inválidos, aplica
        fallbacks seguros antes de propagar el error, para garantizar que
        siempre se retorne un objeto tipado coherente con el esquema.

        Args:
            raw_json:    Cadena JSON devuelta por GPT-4o.
            analysis_id: UUID del análisis en curso (para trazabilidad).
            fragments:   Fragmentos RETIE recuperados (fuente de fallback).

        Returns:
            AnalysisResponse: Objeto de respuesta completamente validado.

        Raises:
            RuntimeError: Si el JSON no puede parsearse o le faltan campos
                          críticos que no tienen fallback posible.
        """
        try:
            data = json.loads(raw_json)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"La respuesta del LLM no es JSON válido: {exc}\n"
                f"Respuesta recibida: {raw_json[:200]}"
            ) from exc

        # Normalizar risk_level con fallback a "medio" si es inválido
        raw_risk = str(data.get("risk_level", "medio")).lower()
        try:
            risk_level = RiskLevel(raw_risk)
        except ValueError:
            logger.warning(f"[{analysis_id}] risk_level inválido '{raw_risk}', usando 'medio'")
            risk_level = RiskLevel.MEDIO

        # Construir ArticleReference desde el JSON o desde el primer fragmento
        article_ref = self._extract_article_reference(data, fragments)

        # Normalizar confidence_score al rango [0, 100]
        raw_score = data.get("confidence_score", 75.0)
        try:
            confidence_score = float(raw_score)
            confidence_score = max(0.0, min(100.0, confidence_score))
        except (TypeError, ValueError):
            confidence_score = 75.0

        # Validar que technical_recommendation cumpla min_length=20
        recommendation = str(data.get("technical_recommendation", ""))
        if len(recommendation) < 20:
            raise RuntimeError(
                "El LLM no generó una recomendación técnica válida "
                f"(longitud={len(recommendation)}). Reintenta la solicitud."
            )

        # findings: lista de strings, máximo 5
        raw_findings = data.get("findings", [])
        findings = [str(f) for f in raw_findings if str(f).strip()][:5] or None

        return AnalysisResponse(
            analysis_id=analysis_id,
            risk_level=risk_level,
            technical_recommendation=recommendation,
            retie_article=article_ref,
            findings=findings,
            confidence_score=confidence_score,
            timestamp=datetime.utcnow(),
        )

    @staticmethod
    def _extract_article_reference(
        data: dict,
        fragments: List[RetieFragment],
    ) -> ArticleReference:
        """
        Extrae o construye una ArticleReference desde la respuesta del LLM.

        Si el LLM no proporcionó todos los campos, recurre al primer
        fragmento RETIE recuperado como fuente de fallback.

        Args:
            data:      Diccionario parseado de la respuesta JSON del LLM.
            fragments: Fragmentos RETIE recuperados por el RAG.

        Returns:
            ArticleReference: Referencia al artículo principal aplicable.
        """
        article_number = str(data.get("article_number", "")).strip()
        article_title = str(data.get("article_title", "")).strip()
        article_text = str(data.get("article_text", "")).strip()

        # Fallback: usar el fragmento más relevante si el LLM no completó los campos
        if (not article_number or not article_title or not article_text) and fragments:
            top_fragment = fragments[0]
            article_number = article_number or "Ver RETIE"
            article_title = article_title or f"Fragmento pág. {top_fragment.page_number}"
            article_text = article_text or top_fragment.fragment_text[:400]

        # Fallback final si tampoco hay fragmentos
        article_number = article_number or "RETIE"
        article_title = article_title or "Reglamento Técnico de Instalaciones Eléctricas"
        article_text = article_text or "Ver Resolución 90708 de 2013."

        return ArticleReference(
            article_number=article_number,
            article_title=article_title,
            article_text=article_text[:2000],  # respetar max_length del schema
        )

    # -------------------------------------------------------------------------
    # Métodos privados: gestión de timeouts
    # -------------------------------------------------------------------------

    @staticmethod
    def _run_with_timeout(fn, timeout: int, step_name: str):
        """
        Ejecuta una función síncrona con un timeout estricto.

        Usa ``concurrent.futures.ThreadPoolExecutor`` para correr ``fn``
        en un hilo separado. Si no termina dentro de ``timeout`` segundos,
        lanza ``TimeoutError`` con un mensaje descriptivo.

        Args:
            fn:        Callable sin argumentos que retorna el resultado.
            timeout:   Segundos máximos de espera.
            step_name: Nombre del paso (para mensajes de error y logs).

        Returns:
            El valor retornado por ``fn``.

        Raises:
            TimeoutError: Si ``fn`` no termina dentro del timeout.
            Exception:    Cualquier excepción lanzada por ``fn`` se re-lanza.
        """
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(fn)
            try:
                return future.result(timeout=timeout)
            except FuturesTimeoutError:
                future.cancel()
                raise TimeoutError(
                    f"El paso '{step_name}' superó el timeout de {timeout}s. "
                    "Verifica la conectividad con los servicios externos "
                    "(OpenAI API, ChromaDB) e intenta de nuevo."
                )


# ============================================================================
# Dependency Injection para FastAPI
# ============================================================================


def get_orchestrator(
    settings: Settings = Depends(get_settings_dependency),
    vision_analyzer: VisionAnalyzer = Depends(get_vision_analyzer),
    retrieval_service: RetrievalService = Depends(get_retrieval_service),
) -> RetieOrchestrator:
    """
    Dependency injection de ``RetieOrchestrator`` para controladores FastAPI.

    FastAPI resuelve automáticamente los servicios dependientes
    (``VisionAnalyzer``, ``RetrievalService``) antes de construir el
    orquestador, siguiendo el grafo de dependencias declarado con Depends().

    Args:
        settings:         Configuración de la aplicación.
        vision_analyzer:  Servicio de análisis visual (inyectado por FastAPI).
        retrieval_service: Servicio RAG (inyectado por FastAPI).

    Returns:
        RetieOrchestrator: Instancia lista para procesar solicitudes.

    Uso en un controlador:
        ```python
        from services.orchestrator import get_orchestrator, RetieOrchestrator
        from fastapi import Depends, UploadFile, File

        @router.post("/analyze-image")
        async def analyze_image(
            file: UploadFile = File(...),
            orchestrator: RetieOrchestrator = Depends(get_orchestrator),
        ):
            image_bytes = await file.read()
            result = orchestrator.process_full_analysis(
                image_source=image_bytes,
                mime_type=file.content_type,
            )
            return result
        ```
    """
    return RetieOrchestrator(
        vision_analyzer=vision_analyzer,
        retrieval_service=retrieval_service,
        settings=settings,
    )
