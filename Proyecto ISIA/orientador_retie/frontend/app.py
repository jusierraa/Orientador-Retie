"""
============================================================================
ORIENTADOR RETIE - Interfaz de Usuario (Streamlit)
============================================================================
Descripción: Interfaz web para análisis de instalaciones eléctricas con IA
             basado en el Reglamento Técnico de Instalaciones Eléctricas
             (RETIE) de Colombia - Resolución 90708 de 2013.
Autor: Frontend Development Team
Fecha: Abril 2026
============================================================================
"""

import streamlit as st
import requests
from PIL import Image

# ============================================================================
# Configuración de la Página
# ============================================================================

st.set_page_config(
    page_title="Orientador RETIE",
    page_icon="⚡",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# ============================================================================
# Constantes
# ============================================================================

BACKEND_URL = "http://localhost:8000"
ANALYZE_ENDPOINT = f"{BACKEND_URL}/api/v1/analyze"

RISK_COLORS = {
    "bajo": ("success", "Riesgo Bajo"),
    "medio": ("warning", "Riesgo Medio"),
    "alto": ("error", "Riesgo Alto"),
    "critico": ("error", "Riesgo CRITICO"),
}

# ============================================================================
# Estilos personalizados
# ============================================================================

st.markdown(
    """
    <style>
        /* Cabecera principal */
        .main-header {
            background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
            padding: 2rem 2.5rem;
            border-radius: 12px;
            margin-bottom: 1.5rem;
            border-left: 5px solid #e94560;
        }
        .main-header h1 {
            color: #ffffff;
            font-size: 2.2rem;
            margin: 0 0 0.4rem 0;
            font-weight: 700;
            letter-spacing: -0.5px;
        }
        .main-header p {
            color: #a8b2c1;
            font-size: 1rem;
            margin: 0;
            line-height: 1.5;
        }

        /* Tarjeta de resultado */
        .result-card {
            background: #f8f9fa;
            border-radius: 10px;
            padding: 1.4rem 1.6rem;
            margin: 0.8rem 0;
            border: 1px solid #e2e8f0;
        }
        .result-card h4 {
            color: #2d3748;
            margin: 0 0 0.6rem 0;
            font-size: 0.85rem;
            text-transform: uppercase;
            letter-spacing: 0.8px;
            font-weight: 600;
        }
        .result-card p {
            color: #4a5568;
            margin: 0;
            line-height: 1.6;
            font-size: 0.97rem;
        }

        /* Badge de nivel de riesgo */
        .risk-badge {
            display: inline-block;
            padding: 0.3rem 1rem;
            border-radius: 20px;
            font-weight: 700;
            font-size: 0.9rem;
            margin-bottom: 0.5rem;
        }

        /* Artículo RETIE */
        .retie-article {
            background: #eef2ff;
            border-left: 4px solid #4f46e5;
            border-radius: 0 8px 8px 0;
            padding: 1rem 1.2rem;
            margin: 0.5rem 0;
        }
        .retie-article .article-num {
            color: #4f46e5;
            font-weight: 700;
            font-size: 0.82rem;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }
        .retie-article .article-title {
            color: #1e1b4b;
            font-weight: 600;
            font-size: 1rem;
            margin: 0.2rem 0;
        }
        .retie-article .article-text {
            color: #3730a3;
            font-size: 0.9rem;
            line-height: 1.55;
            font-style: italic;
        }

        /* Hallazgo individual */
        .finding-item {
            display: flex;
            align-items: flex-start;
            gap: 0.6rem;
            padding: 0.4rem 0;
            border-bottom: 1px solid #e2e8f0;
            color: #374151;
            font-size: 0.95rem;
        }
        .finding-item:last-child { border-bottom: none; }

        /* Confianza */
        .confidence-label {
            color: #6b7280;
            font-size: 0.82rem;
            text-align: right;
            margin-top: 0.3rem;
        }

        /* Ocultar hamburger y footer de Streamlit */
        #MainMenu { visibility: hidden; }
        footer    { visibility: hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ============================================================================
# Cabecera principal
# ============================================================================

st.markdown(
    """
    <div class="main-header">
        <h1>⚡ Orientador RETIE</h1>
        <p>
            Análisis inteligente de instalaciones eléctricas basado en el
            <strong style="color:#e2e8f0;">Reglamento Técnico de Instalaciones Eléctricas
            (RETIE)</strong> de Colombia — Resolución 90708 de 2013.<br>
            Sube una foto de tu instalación y obtén recomendaciones técnicas
            personalizadas en segundos.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

# ============================================================================
# Columnas de entrada
# ============================================================================

col_upload, col_form = st.columns([1, 1], gap="large")

with col_upload:
    st.subheader("Imagen de la instalación")
    uploaded_file = st.file_uploader(
        label="Arrastra o selecciona una imagen",
        type=["jpg", "jpeg", "png"],
        help="Formatos admitidos: JPG y PNG. Tamaño máximo recomendado: 10 MB.",
        label_visibility="collapsed",
    )

    if uploaded_file is not None:
        image = Image.open(uploaded_file)
        st.image(image, caption=uploaded_file.name, use_column_width=True)

with col_form:
    st.subheader("Descripción del problema")
    description = st.text_area(
        label="Descripción",
        placeholder=(
            "Describe lo que observas en la instalación:\n"
            "• Tipo de instalación (residencial, industrial…)\n"
            "• Problemas visibles (cables expuestos, oxidación…)\n"
            "• Equipos presentes (panel, breakers, tomacorrientes…)"
        ),
        height=160,
        max_chars=1000,
        label_visibility="collapsed",
    )

    user_context = st.text_input(
        label="Contexto adicional (opcional)",
        placeholder="Ej: Bodega industrial en Bogotá, construcción de 1990",
        help="Información sobre el entorno, uso o antigüedad de la instalación.",
    )

    analyze_btn = st.button(
        "Analizar con RETIE",
        type="primary",
        use_container_width=True,
        disabled=(not description.strip()),
    )

# ============================================================================
# Funciones auxiliares
# ============================================================================


def validate_input(description: str) -> bool:
    """Valida que la descripción cumpla con los requisitos mínimos."""
    if len(description.strip()) < 10:
        st.warning(
            "Por favor escribe una descripción más detallada "
            "(mínimo 10 caracteres) para obtener un análisis preciso."
        )
        return False
    return True


def call_backend_api(payload: dict) -> dict:
    """Realiza la llamada al backend y maneja errores de conexión."""
    try:
        response = requests.post(ANALYZE_ENDPOINT, json=payload, timeout=60)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.ConnectionError:
        st.error(
            "No se pudo conectar con el servidor. "
            "Verifica que el backend esté en ejecución en `http://localhost:8000`."
        )
        st.stop()
    except requests.exceptions.Timeout:
        st.error("El servidor tardó demasiado en responder. Intenta de nuevo en unos momentos.")
        st.stop()
    except requests.exceptions.HTTPError as exc:
        detail = ""
        try:
            detail = exc.response.json().get("detail", "")
        except Exception:
            pass
        st.error(f"Error del servidor ({exc.response.status_code}): {detail or str(exc)}")
        st.stop()
    except Exception as exc:
        st.error(f"Error inesperado: {exc}")
        st.stop()


# ============================================================================
# Lógica de análisis
# ============================================================================

if analyze_btn:
    if not validate_input(description):
        st.stop()

    payload = {
        "description": description.strip(),
        "image_name": uploaded_file.name if uploaded_file else None,
        "user_context": user_context.strip() if user_context.strip() else None,
    }

    with st.spinner("Analizando instalación con IA y consultando el RETIE…"):
        result = call_backend_api(payload)

    # ========================================================================
    # Visualización de resultados
    # ========================================================================

    st.divider()
    st.subheader("Resultado del análisis")

    risk_level = result.get("risk_level", "bajo").lower()
    alert_type, risk_label = RISK_COLORS.get(risk_level, ("info", risk_level.capitalize()))
    confidence = result.get("confidence_score", 0.0)

    # --- Alerta de riesgo ---
    risk_icon = {
        "bajo": "✅",
        "medio": "⚠️",
        "alto": "🔴",
        "critico": "🚨",
    }.get(risk_level, "ℹ️")

    alert_msg = f"{risk_icon} **Nivel de riesgo: {risk_label}**"

    if alert_type == "error":
        st.error(alert_msg)
    elif alert_type == "warning":
        st.warning(alert_msg)
    else:
        st.success(alert_msg)

    # --- Indicador de confianza ---
    st.markdown(
        f'<p class="confidence-label">'
        f"Confianza del análisis: <strong>{confidence:.1f}%</strong>"
        f"</p>",
        unsafe_allow_html=True,
    )

    # --- Recomendación técnica ---
    st.markdown(
        f"""
        <div class="result-card">
            <h4>Recomendación técnica</h4>
            <p>{result.get("technical_recommendation", "Sin recomendación disponible.")}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # --- Artículo del RETIE citado ---
    article = result.get("retie_article", {})
    if article:
        st.markdown(
            f"""
            <div class="retie-article">
                <div class="article-num">Artículo {article.get("article_number", "—")}</div>
                <div class="article-title">{article.get("article_title", "")}</div>
                <div class="article-text">"{article.get("article_text", "")}"</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # --- Hallazgos específicos ---
    findings = result.get("findings")
    if findings:
        st.markdown("**Hallazgos identificados:**")
        findings_html = "".join(
            f'<div class="finding-item"><span>•</span><span>{f}</span></div>' for f in findings
        )
        st.markdown(
            f'<div class="result-card" style="padding: 1rem 1.4rem;">{findings_html}</div>',
            unsafe_allow_html=True,
        )

    # --- ID del análisis (expandible) ---
    with st.expander("Detalles del análisis", expanded=False):
        analysis_id = result.get("analysis_id", "—")
        timestamp = result.get("timestamp", "—")
        st.markdown(f"**ID de análisis:** `{analysis_id}`")
        st.markdown(f"**Fecha/hora:** `{timestamp}`")
        st.json(result)

# ============================================================================
# Footer informativo
# ============================================================================

st.markdown("---")
st.markdown(
    "<p style='text-align:center; color:#9ca3af; font-size:0.82rem;'>"
    "Orientador RETIE · Análisis basado en IA · "
    "Resolución 90708 de 2013 (MinMinas Colombia)"
    "</p>",
    unsafe_allow_html=True,
)
