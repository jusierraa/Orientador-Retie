# ============================================================================
# ORIENTADOR RETIE - Script de Inicio Rápido (Windows PowerShell)
# ============================================================================
# Descripción: Automatiza el despliegue local del sistema completo
# Uso: .\start.ps1
# ============================================================================

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  ORIENTADOR RETIE - Inicio Rápido" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# ── Verificar prerrequisitos ────────────────────────────────────────────────
Write-Host "[1/5] Verificando Docker..." -ForegroundColor Yellow

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: Docker no está instalado o no está en PATH" -ForegroundColor Red
    Write-Host "Instalar desde: https://docs.docker.com/desktop/install/windows-install/" -ForegroundColor Red
    exit 1
}

if (-not (Get-Command docker-compose -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: Docker Compose no está instalado" -ForegroundColor Red
    exit 1
}

Write-Host "  ✓ Docker encontrado" -ForegroundColor Green

# ── Verificar archivo .env ──────────────────────────────────────────────────
Write-Host "[2/5] Verificando configuración..." -ForegroundColor Yellow

if (-not (Test-Path ".env")) {
    Write-Host "  ! Archivo .env no encontrado. Creando desde plantilla..." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"
    Write-Host "" -ForegroundColor Red
    Write-Host "  ⚠️  IMPORTANTE: Edita el archivo .env y configura tu OPENAI_API_KEY" -ForegroundColor Red
    Write-Host "  📝 Obtén tu clave en: https://platform.openai.com/api-keys" -ForegroundColor Yellow
    Write-Host "" -ForegroundColor Red
    
    $continue = Read-Host "¿Has configurado la API Key en .env? (s/n)"
    if ($continue -ne "s") {
        Write-Host "Abortando. Configura .env y vuelve a ejecutar el script." -ForegroundColor Red
        exit 1
    }
}

# Verificar que la API Key no sea el placeholder
$envContent = Get-Content ".env" -Raw
if ($envContent -match "sk-your-openai-api-key-here" -or $envContent -match "sk-proj-your-key-here") {
    Write-Host "" -ForegroundColor Red
    Write-Host "  ⚠️  ADVERTENCIA: La OPENAI_API_KEY parece ser un placeholder" -ForegroundColor Red
    Write-Host "  Por favor, configura una clave real en el archivo .env" -ForegroundColor Yellow
    Write-Host "" -ForegroundColor Red
}

Write-Host "  ✓ Archivo .env encontrado" -ForegroundColor Green

# ── Detener contenedores existentes ─────────────────────────────────────────
Write-Host "[3/5] Limpiando contenedores existentes..." -ForegroundColor Yellow
docker-compose down 2>$null
Write-Host "  ✓ Limpieza completada" -ForegroundColor Green

# ── Construir imágenes ──────────────────────────────────────────────────────
Write-Host "[4/5] Construyendo imágenes Docker..." -ForegroundColor Yellow
Write-Host "  (Esto puede tomar varios minutos en la primera ejecución)" -ForegroundColor Gray

docker-compose build --no-cache

if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: La construcción de imágenes falló" -ForegroundColor Red
    exit 1
}

Write-Host "  ✓ Imágenes construidas exitosamente" -ForegroundColor Green

# ── Levantar servicios ──────────────────────────────────────────────────────
Write-Host "[5/5] Levantando servicios..." -ForegroundColor Yellow

docker-compose up -d

if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Falló al levantar los servicios" -ForegroundColor Red
    exit 1
}

Write-Host "  ✓ Servicios iniciados" -ForegroundColor Green

# ── Esperar a que los servicios estén saludables ────────────────────────────
Write-Host "" -ForegroundColor Cyan
Write-Host "Esperando a que los servicios estén listos..." -ForegroundColor Yellow
Start-Sleep -Seconds 10

# ── Verificar estado ────────────────────────────────────────────────────────
Write-Host "" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Estado de los Servicios" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

docker-compose ps

# ── Información de acceso ───────────────────────────────────────────────────
Write-Host "" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Green
Write-Host "  ✓ DESPLIEGUE EXITOSO" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Accede a los servicios en:" -ForegroundColor White
Write-Host "  • Frontend (Streamlit): " -NoNewline -ForegroundColor White
Write-Host "http://localhost:8501" -ForegroundColor Cyan
Write-Host "  • Backend (FastAPI):    " -NoNewline -ForegroundColor White
Write-Host "http://localhost:8000" -ForegroundColor Cyan
Write-Host "  • API Docs (Swagger):   " -NoNewline -ForegroundColor White
Write-Host "http://localhost:8000/docs" -ForegroundColor Cyan
Write-Host "  • ChromaDB:             " -NoNewline -ForegroundColor White
Write-Host "http://localhost:8001" -ForegroundColor Cyan
Write-Host ""
Write-Host "Comandos útiles:" -ForegroundColor White
Write-Host "  • Ver logs:             " -NoNewline -ForegroundColor White
Write-Host "docker-compose logs -f" -ForegroundColor Yellow
Write-Host "  • Detener servicios:    " -NoNewline -ForegroundColor White
Write-Host "docker-compose down" -ForegroundColor Yellow
Write-Host "  • Reiniciar:            " -NoNewline -ForegroundColor White
Write-Host "docker-compose restart" -ForegroundColor Yellow
Write-Host ""
Write-Host "========================================" -ForegroundColor Green

# Abrir navegador automáticamente (opcional)
$openBrowser = Read-Host "¿Deseas abrir el frontend en el navegador? (s/n)"
if ($openBrowser -eq "s") {
    Start-Process "http://localhost:8501"
}
