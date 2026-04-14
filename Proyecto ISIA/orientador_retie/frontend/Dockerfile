# ============================================================================
# ORIENTADOR RETIE - Frontend Dockerfile
# ============================================================================
# Descripción: Imagen para el servicio Frontend (Streamlit)
# Base: Python 3.10-slim
# ============================================================================

FROM python:3.10-slim

# ── Metadata ────────────────────────────────────────────────────────────────
LABEL maintainer="Equipo Orientador RETIE"
LABEL description="Frontend interactivo Streamlit para Orientador RETIE"
LABEL version="1.0.0"

# ── Variables de entorno ────────────────────────────────────────────────────
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_HOME=/app

WORKDIR $APP_HOME

# ── Instalación de dependencias ────────────────────────────────────────────
COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install -r requirements.txt

# ── Copiar código de la aplicación ─────────────────────────────────────────
COPY . .

# ── Usuario no privilegiado ────────────────────────────────────────────────
RUN useradd -m -u 1000 appuser && \
    chown -R appuser:appuser $APP_HOME
USER appuser

# ── Exposición de puerto ────────────────────────────────────────────────────
EXPOSE 8501

# ── Health Check ────────────────────────────────────────────────────────────
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8501/_stcore/health || exit 1

# ── Comando de inicio ───────────────────────────────────────────────────────
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
