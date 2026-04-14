# Orientador RETIE — Frontend (Streamlit)

Interfaz web para análisis de instalaciones eléctricas con IA, basada en el **Reglamento Técnico de Instalaciones Eléctricas (RETIE)** — Resolución 90708 de 2013.

---

## Requisitos

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) instalado y corriendo.
- No se requiere Python local.

---

## Inicio rápido

Todos los comandos se ejecutan desde la carpeta `frontend/` del proyecto.

### Paso 1 — Construir la imagen

```powershell
docker build -t retie-frontend .
```

> Solo necesitas repetir este paso si cambias `requirements.txt`, `Dockerfile` o `app.py`.

### Paso 2 — Ejecutar el contenedor

```powershell
docker run -p 8501:8501 retie-frontend
```

Abre el navegador en **http://localhost:8501**

---

## Conectar con el backend

La app necesita el backend de FastAPI para procesar los análisis. La URL del backend se configura con la variable de entorno `BACKEND_URL`.

### Escenario A — Backend corriendo en tu máquina (modo desarrollo)

```powershell
# Windows / Mac (Docker Desktop)
docker run -p 8501:8501 -e BACKEND_URL=http://host.docker.internal:8000 retie-frontend

# Linux (--network host da acceso directo al host)
docker run --network host -e BACKEND_URL=http://localhost:8000 retie-frontend
```

### Escenario B — Backend en otro contenedor Docker (red compartida)

```powershell
# 1. Crear una red compartida
docker network create retie-net

# 2. Levantar el backend en esa red (desde la raíz del proyecto)
docker run -d --name backend --network retie-net -p 8000:8000 retie-backend

# 3. Levantar el frontend apuntando al contenedor del backend
docker run -p 8501:8501 --network retie-net -e BACKEND_URL=http://backend:8000 retie-frontend
```

### Escenario C — Docker Compose (recomendado en producción)

Si el proyecto tiene un `docker-compose.yml`, basta con:

```powershell
docker compose up
```

Las variables de entorno y la red entre servicios se configuran automáticamente en el compose.

---

## Referencia de opciones

| Variable de entorno | Valor por defecto | Descripción |
|---------------------|-------------------|-------------|
| `BACKEND_URL` | `http://localhost:8000` | URL base del servicio backend FastAPI |

| Puerto | Protocolo | Descripción |
|--------|-----------|-------------|
| `8501` | HTTP | Interfaz web de Streamlit |

---

## Comandos útiles

```powershell
# Reconstruir imagen sin caché (tras actualizar dependencias)
docker build -t retie-frontend . --no-cache

# Ver logs del contenedor en tiempo real
docker logs -f <container_id>

# Verificar estado del health check
docker inspect --format='{{.State.Health.Status}}' <container_id>

# Detener el contenedor
docker stop <container_id>

# Ejecutar en segundo plano (modo detached)
docker run -d -p 8501:8501 -e BACKEND_URL=http://host.docker.internal:8000 retie-frontend
```

---

## Estructura de archivos

```
frontend/
├── app.py            ← Aplicación Streamlit (toda la lógica de UI)
├── requirements.txt  ← Dependencias Python del frontend (streamlit, requests, pillow)
├── Dockerfile        ← Imagen Docker para el servicio frontend
└── README.md         ← Este archivo
```

---

## Solución de problemas

| Síntoma | Causa probable | Solución |
|---------|----------------|----------|
| `connection refused` al analizar | El backend no está corriendo o la URL es incorrecta | Verificar `BACKEND_URL` y que el backend esté activo |
| Puerto 8501 ocupado | Otro proceso usa ese puerto | Cambiar con `-p 8502:8501` y acceder en `http://localhost:8502` |
| La imagen tarda en construirse | Primera descarga de `python:3.11-slim` | Normal en la primera ejecución; las siguientes son rápidas |
| Health check en estado `starting` | El contenedor está inicializando | Esperar ~40 segundos; Streamlit tarda en arrancar |
