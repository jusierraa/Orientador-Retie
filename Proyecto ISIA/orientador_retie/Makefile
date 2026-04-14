# ============================================================================
# ORIENTADOR RETIE - Makefile para Comandos Comunes
# ============================================================================
# Uso: make <comando>
# Nota: Requiere Make en Windows (instalar con: choco install make)
# ============================================================================

.PHONY: help build up down logs clean test shell-backend shell-frontend health

# ── Ayuda ───────────────────────────────────────────────────────────────────
help:
	@echo "=========================================="
	@echo "  ORIENTADOR RETIE - Comandos Make"
	@echo "=========================================="
	@echo ""
	@echo "Desarrollo:"
	@echo "  make build          - Construir todas las imágenes"
	@echo "  make up             - Levantar servicios"
	@echo "  make down           - Detener servicios"
	@echo "  make restart        - Reiniciar servicios"
	@echo "  make logs           - Ver logs en tiempo real"
	@echo ""
	@echo "Depuración:"
	@echo "  make shell-backend  - Entrar al contenedor backend"
	@echo "  make shell-frontend - Entrar al contenedor frontend"
	@echo "  make health         - Verificar estado de servicios"
	@echo ""
	@echo "Testing:"
	@echo "  make test           - Ejecutar pruebas"
	@echo "  make test-cov       - Ejecutar pruebas con cobertura"
	@echo ""
	@echo "Limpieza:"
	@echo "  make clean          - Detener y eliminar contenedores"
	@echo "  make clean-all      - Limpieza completa (incluye volúmenes)"
	@echo ""

# ── Desarrollo ──────────────────────────────────────────────────────────────
build:
	@echo "Construyendo imágenes..."
	docker-compose build

up:
	@echo "Levantando servicios..."
	docker-compose up -d
	@echo ""
	@echo "✓ Servicios iniciados:"
	@echo "  Frontend:  http://localhost:8501"
	@echo "  Backend:   http://localhost:8000"
	@echo "  ChromaDB:  http://localhost:8001"

down:
	@echo "Deteniendo servicios..."
	docker-compose down

restart:
	@echo "Reiniciando servicios..."
	docker-compose restart

logs:
	docker-compose logs -f

# ── Depuración ──────────────────────────────────────────────────────────────
shell-backend:
	docker-compose exec backend /bin/bash

shell-frontend:
	docker-compose exec frontend /bin/sh

health:
	@echo "Verificando servicios..."
	@docker-compose ps
	@echo ""
	@echo "Health checks:"
	@curl -s http://localhost:8000/health || echo "Backend: ❌ No disponible"
	@curl -s http://localhost:8001/api/v1/heartbeat || echo "ChromaDB: ❌ No disponible"

# ── Testing ─────────────────────────────────────────────────────────────────
test:
	docker-compose exec backend pytest tests/ -v

test-cov:
	docker-compose exec backend pytest tests/ --cov=. --cov-report=html

# ── Limpieza ────────────────────────────────────────────────────────────────
clean:
	@echo "Limpiando contenedores..."
	docker-compose down
	docker system prune -f

clean-all:
	@echo "⚠️  ADVERTENCIA: Esto eliminará todos los datos persistentes"
	@echo "Presiona Ctrl+C para cancelar, Enter para continuar..."
	@read
	docker-compose down -v
	docker system prune -af --volumes

# ── Instalación inicial ─────────────────────────────────────────────────────
setup:
	@echo "Configuración inicial..."
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo "✓ Archivo .env creado"; \
		echo "⚠️  IMPORTANTE: Edita .env y configura OPENAI_API_KEY"; \
	else \
		echo "✓ .env ya existe"; \
	fi

# ── Desarrollo rápido ───────────────────────────────────────────────────────
dev: setup build up
	@echo ""
	@echo "=========================================="
	@echo "  ✓ Entorno de desarrollo listo"
	@echo "=========================================="
