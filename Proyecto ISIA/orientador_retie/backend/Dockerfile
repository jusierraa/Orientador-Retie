# ============================================================================
# ORIENTADOR RETIE - Backend Dockerfile
# ============================================================================
# Descripción: Imagen optimizada para el servicio Backend (FastAPI)
# Base: Python 3.10-slim (Debian-based, lightweight)
# Arquitectura: Multi-stage build para reducir tamaño final
# ============================================================================

FROM python:3.10-slim as base

# ── Metadata ────────────────────────────────────────────────────────────────
LABEL maintainer="Equipo Orientador RETIE"
LABEL description="Backend API para análisis de cumplimiento RETIE con IA"
LABEL version="1.0.0"

# ── Variables de entorno ────────────────────────────────────────────────────
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_HOME=/app

# ── Configuración del sistema ───────────────────────────────────────────────
WORKDIR $APP_HOME

# Instalar dependencias del sistema necesarias para ChromaDB y compilación
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# ── Instalación de dependencias Python ─────────────────────────────────────
# Copiar requirements primero para aprovechar cache de Docker layers
COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install -r requirements.txt

# ── Copiar código de la aplicación ─────────────────────────────────────────
COPY . .

# ── Usuario no privilegiado (Seguridad) ────────────────────────────────────
# Principio de mínimo privilegio - Ley 1581 de Colombia
RUN useradd -m -u 1000 appuser && \
    chown -R appuser:appuser $APP_HOME
USER appuser

# ── Exposición de puerto ────────────────────────────────────────────────────
EXPOSE 8000

# ── Health Check ────────────────────────────────────────────────────────────
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# ── Comando de inicio ───────────────────────────────────────────────────────
# Usar uvicorn con reload para desarrollo
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# ── Health Check ────────────────────────────────────────────────────────────
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8000/health')"

# ── Comando de inicio ───────────────────────────────────────────────────────
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
