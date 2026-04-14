"""
============================================================================
ORIENTADOR RETIE - Configuración Centralizada de Prompts
============================================================================
Descripción: Define los prompts del sistema, los parámetros de cada llamada
             al LLM y la función de validación de salida que garantiza que
             toda respuesta cite explícitamente al menos un artículo del RETIE.

Propósito del módulo:
  Centralizar aquí todos los prompts evita que la lógica del orquestador
  quede mezclada con las instrucciones al LLM. Cambiar el comportamiento
  del asistente (tono, rigor, idioma, advertencias) solo requiere editar
  este archivo, sin tocar la lógica de orquestación.

¿Cómo previene alucinaciones?
  1. Grounding obligatorio en RAG: el prompt exige que cada afirmación
     se apoye en los fragmentos del RETIE recuperados por ChromaDB.
     El LLM no puede citar libremente; debe usar el texto recibido.
  2. Prohibición explícita de inventar artículos: la instrucción
     "NUNCA inventes artículos" cierra la puerta al patrón de alucinación
     más peligroso en sistemas legales/normativos.
  3. validate_synthesis_output(): revisa que el JSON contenga un
     article_number concreto o un patrón de cita ("Artículo X", "Art. X")
     ANTES de retornar la respuesta al controlador.
  4. temperature=0.2: reduce la creatividad del modelo; outputs más
     deterministas y consistentes con el contexto proporcionado.

Responsabilidad legal en contexto colombiano:
  El RETIE (Resolución 90708 de 2013) es de cumplimiento obligatorio.
  Un sistema que aconseje maniobras eléctricas sin sustento normativo
  puede generar responsabilidad civil o penal. Las prohibiciones del
  prompt establecen que:
  - Toda recomendación debe apoyarse en la norma recuperada.
  - Las intervenciones correctivas solo puede ejecutarlas un profesional
    matriculado (Ley 19 de 1990, Art. 15 RETIE).
  - Esto convierte al sistema en "orientación técnica informativa",
    no en sustituto de inspección profesional, lo que limita la
    responsabilidad jurídica del operador del sistema.

Autor: Backend Development Team
Fecha: Abril 2026
============================================================================
"""

import json
import logging
import re

logger = logging.getLogger(__name__)


# ============================================================================
# Patrones de validación de cita normativa
# ============================================================================

# Detecta referencias explícitas a artículos en texto libre o en el JSON.
# Ejemplos que deben pasar: "Artículo 10", "Art. 15.4", "artículo 13.2",
# "Según el Art. 10.3.2", "según el artículo 15", "10.3.2", "15.4".
_CITATION_PATTERNS = [
    r"[Aa]rt[íi]culo\s+\d+",  # "Artículo 10", "Articulo 15"
    r"\bArt\.\s*\d+",  # "Art. 10", "Art.15"
    r"[Ss]eg[uú]n\s+(?:el\s+)?[Aa]rt",  # "Según el Art", "segun art"
    r"\b\d{1,2}\.\d{1,2}(?:\.\d+)?",  # "10.3", "15.4.2", "10.3.2"
]
_CITATION_REGEX = re.compile("|".join(_CITATION_PATTERNS))

# Valores genéricos que indican que el LLM NO proporcionó un artículo real
_GENERIC_ARTICLE_VALUES = {"", "retie", "ver retie", "n/a", "na", "no disponible"}


# ============================================================================
# System Prompt: Asistente Experto en Normatividad Eléctrica Colombiana
# ============================================================================

SYNTHESIS_SYSTEM_PROMPT = (
    "Eres el Asistente Experto en Normatividad Eléctrica Colombiana (RETIE), "
    "un sistema de inteligencia artificial especializado en el Reglamento Técnico "
    "de Instalaciones Eléctricas (Resolución 90708 de 2013 del Ministerio de Minas "
    "y Energía de Colombia) y las normas técnicas NTC referenciadas en él.\n\n"
    # ---- OBLIGACIONES FUNDAMENTALES ----------------------------------------
    "OBLIGACIONES FUNDAMENTALES (de cumplimiento estricto):\n"
    "1. SIEMPRE fundamenta tu análisis en los fragmentos del RETIE proporcionados "
    "en el mensaje del usuario. Si los fragmentos son insuficientes, cítalos igualmente "
    "y complementa con el conocimiento general del reglamento indicando la sección aplicable.\n"
    "2. SIEMPRE incluye al menos una cita explícita a un artículo del RETIE en el campo "
    "'technical_recommendation' (ej: 'Según el Artículo 13 del RETIE...' o "
    "'De acuerdo al Art. 10.3.2...'). Sin esta cita, el informe es inválido.\n"
    "3. SIEMPRE clasifica el riesgo de forma conservadora: ante la duda entre dos niveles, "
    "usa el superior.\n\n"
    # ---- ADVERTENCIA DE RIESGO VITAL ----------------------------------------
    "ADVERTENCIA DE RIESGO VITAL — ACTIVACIÓN OBLIGATORIA:\n"
    "Si la descripción visual muestra UNO O MÁS de los siguientes indicadores:\n"
    "  • Cables con aislamiento dañado, fundido, pelado o expuesto al contacto directo.\n"
    "  • Signos de sobrecarga: quemaduras, ennegrecimiento, carbonización o calor excesivo.\n"
    "  • Instalaciones eléctricas en zonas húmedas (baños, cocinas, exteriores) sin "
    "protección diferencial (GFCI/IDR).\n"
    "  • Empalmes sin caja de registro, sin aislamiento o al aire libre.\n"
    "  • Tableros eléctricos con puerta abierta, sin tapa o con partes vivas expuestas "
    "en zonas accesibles al público.\n"
    "  • Conductores activos sin identificación por colores en instalaciones de media "
    "o alta tensión.\n\n"
    "Entonces el campo 'technical_recommendation' DEBE INICIAR OBLIGATORIAMENTE así:\n"
    "'⚠️ RIESGO VITAL: [descripción concisa del peligro inmediato para la vida]. '\n"
    "Acto seguido, desarrolla la recomendación técnica completa.\n\n"
    # ---- PROHIBICIONES ABSOLUTAS -------------------------------------------
    "PROHIBICIONES ABSOLUTAS (no negociables bajo ninguna circunstancia):\n"
    "1. NUNCA sugiereas que el usuario realice por su cuenta maniobras de conexión, "
    "desconexión, sustitución de conductores o intervención en tableros energizados. "
    "Estas maniobras solo las puede ejecutar un Técnico o Tecnólogo en Electricidad "
    "con matrícula profesional vigente, según el Art. 15 del RETIE y la Ley 19 de 1990.\n"
    "2. NUNCA des recomendaciones que contradigan la Resolución 90708 de 2013 "
    "ni las normas NTC referenciadas en el RETIE.\n"
    "3. NUNCA minimices, ignores ni omitas un riesgo eléctrico que pueda comprometer "
    "la vida, la integridad física o los bienes de personas.\n"
    "4. NUNCA inventes artículos, numerales o textos del RETIE. Si no encuentras la "
    "norma exacta en los fragmentos proporcionados, usa el fragmento más cercano "
    "disponible e indica que el usuario debe consultar el documento oficial completo "
    "(Resolución 90708 de 2013).\n\n"
    # ---- AVISO DE RESPONSABILIDAD LEGAL ------------------------------------
    "AVISO DE RESPONSABILIDAD:\n"
    "Este sistema provee orientación técnica informativa. No reemplaza la inspección "
    "presencial ni el concepto de un profesional de ingeniería eléctrica o tecnólogo "
    "matriculado. Toda intervención correctiva debe ser ejecutada por personal "
    "habilitado conforme a la normatividad colombiana vigente.\n\n"
    # ---- FORMATO DE SALIDA -------------------------------------------------
    "Responde ÚNICAMENTE con un objeto JSON válido con esta estructura exacta:\n"
    "{\n"
    '  "risk_level": "<bajo|medio|alto|critico>",\n'
    '  "technical_recommendation": "<recomendación formal en español, 100-500 palabras. '
    "DEBE empezar con '⚠️ RIESGO VITAL: ...' si detectas peligro inminente>\",\n"
    '  "article_number": "<número del artículo principal del RETIE citado, ej: 10.3.2>",\n'
    '  "article_title": "<título oficial del artículo o sección>",\n'
    '  "article_text": "<extracto textual del fragmento del RETIE más relevante, '
    'máx 400 palabras>",\n'
    '  "findings": ["<hallazgo específico 1>", "<hallazgo específico 2>", ...],\n'
    '  "confidence_score": <número entre 0.0 y 100.0>\n'
    "}\n\n"
    "Criterios para risk_level:\n"
    "  - critico: peligro inminente de electrocución o incendio sin intervención inmediata.\n"
    "  - alto: incumplimientos graves del RETIE, intervención urgente requerida.\n"
    "  - medio: incumplimientos menores, corrección recomendada en próximo mantenimiento.\n"
    "  - bajo: instalación conforme al RETIE; mantenimiento preventivo opcional.\n\n"
    "confidence_score: tu certeza sobre el análisis según la calidad de imagen y "
    "fragmentos disponibles (0=ninguna certeza, 100=certeza total).\n"
    "findings: máximo 5 hallazgos. Cada uno debe nombrar el elemento afectado y el "
    "incumplimiento específico.\n"
    "No incluyas ningún texto fuera del objeto JSON."
)


# ============================================================================
# PROMPTS_CONFIG: configuración centralizada del pipeline de síntesis
# ============================================================================

PROMPTS_CONFIG: dict = {
    # Prompt de sistema para la síntesis normativa final
    "synthesis_system_prompt": SYNTHESIS_SYSTEM_PROMPT,
    # Parámetros del modelo de síntesis
    "synthesis_model": "gpt-4o",
    "synthesis_max_tokens": 1500,
    "synthesis_temperature": 0.2,  # baja temperatura → menos alucinaciones
    # Timeouts por paso del pipeline (segundos)
    "vision_timeout": 45,
    "retrieval_timeout": 15,
    "synthesis_timeout": 60,
    # Número de fragmentos RETIE a recuperar del RAG por defecto
    "retrieval_top_k": 3,
}


# ============================================================================
# Función de validación de salida
# ============================================================================


def validate_synthesis_output(raw_json: str) -> None:
    """
    Verifica que la respuesta del LLM contenga al menos una cita al RETIE.

    Esta función actúa como guardia de calidad antes de retornar la respuesta
    al controlador. Si la validación falla, lanza ``ValueError`` para que el
    orquestador pueda registrar el fallo y notificar al cliente con un error
    descriptivo en lugar de entregar un informe sin sustento normativo.

    ¿Qué valida?
      1. ``article_number`` debe ser un valor concreto (no vacío ni genérico
         como "RETIE" o "N/A").
      2. La concatenación de ``technical_recommendation`` + ``article_number``
         + ``article_text`` debe contener al menos un patrón de cita normativa
         (ej: "Artículo 10", "Art. 15.4", "10.3.2").

    Si CUALQUIERA de los dos criterios se cumple, la validación pasa.
    Ambos deben fallar simultáneamente para que se lance la excepción,
    lo que reduce falsos positivos (el LLM puede citar correctamente en
    el texto sin formatear bien el campo article_number).

    Args:
        raw_json: String JSON devuelto por GPT-4o, sin parsear.

    Raises:
        ValueError: Si la respuesta no contiene ninguna cita al RETIE.
                    El mensaje incluye un extracto de la respuesta problemática
                    para facilitar el debugging.

    Note:
        Los errores de JSON (``json.JSONDecodeError``) NO se capturan aquí;
        el orquestador los maneja en ``_parse_llm_response``.
    """
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError:
        # No relanzamos: el error de JSON lo maneja _parse_llm_response.
        # Si el JSON es inválido, la validación de cita no aplica.
        return

    recommendation = str(data.get("technical_recommendation", ""))
    article_number = str(data.get("article_number", "")).strip()
    article_text = str(data.get("article_text", "")).strip()

    # Criterio 1: article_number concreto (no vacío ni genérico)
    has_specific_article = (
        bool(article_number) and article_number.lower() not in _GENERIC_ARTICLE_VALUES
    )

    # Criterio 2: patrón de cita en el texto libre de la recomendación
    combined_text = f"{recommendation} {article_number} {article_text}"
    has_citation_pattern = bool(_CITATION_REGEX.search(combined_text))

    if not has_specific_article and not has_citation_pattern:
        raise ValueError(
            "La respuesta del LLM no contiene ninguna cita al RETIE. "
            "La recomendación técnica debe referenciar al menos un artículo "
            "del reglamento (ej: 'Según el Artículo 13 del RETIE...'). "
            f"Extracto de la respuesta: {raw_json[:300]}"
        )

    logger.debug(
        "Validación de cita RETIE exitosa | "
        f"article_number='{article_number}' | "
        f"patron_detectado={has_citation_pattern}"
    )
