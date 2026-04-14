"""
============================================================================
ORIENTADOR RETIE - Configuration Management
============================================================================
Descripción: Gestión centralizada de configuración mediante Pydantic Settings
Autor: Backend Development Team
Fecha: Abril 2026
Patrón: Settings Pattern con validación estricta
============================================================================
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator
from typing import List, Optional


class Settings(BaseSettings):
    """
    Configuración de la aplicación cargada desde variables de entorno.

    Utiliza Pydantic Settings para:
    - Validación automática de tipos
    - Valores por defecto
    - Carga desde archivo .env
    - Documentación de configuraciones

    Variables de entorno requeridas:
    - OPENAI_API_KEY: Clave de API de OpenAI (obligatoria)

    Variables opcionales:
    - ENVIRONMENT: development, staging, production
    - LOG_LEVEL: DEBUG, INFO, WARNING, ERROR
    - CORS_ORIGINS: Orígenes permitidos para CORS
    """

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="allow"
    )

    # ========================================================================
    # Application Settings
    # ========================================================================

    app_name: str = Field(default="Orientador RETIE API", description="Nombre de la aplicación")

    app_version: str = Field(default="1.0.0", description="Versión de la aplicación")

    environment: str = Field(
        default="development",
        description="Entorno de ejecución: development, staging, production",
    )

    debug: bool = Field(default=True, description="Modo debug (solo para development)")

    log_level: str = Field(
        default="INFO",
        description="Nivel de logging: DEBUG, INFO, WARNING, ERROR, CRITICAL",
    )

    # ========================================================================
    # API Keys & External Services
    # ========================================================================

    openai_api_key: str = Field(
        ...,  # Campo requerido
        description="Clave de API de OpenAI para GPT-4o Vision",
        min_length=20,
    )

    # ========================================================================
    # CORS Configuration
    # ========================================================================

    cors_origins: List[str] = Field(
        default=[
            "http://localhost:8501",
            "http://frontend:8501",
            "http://127.0.0.1:8501",
        ],
        description="Lista de orígenes permitidos para CORS",
    )

    # ========================================================================
    # ChromaDB Configuration
    # ========================================================================

    chroma_host: str = Field(default="chromadb", description="Host de ChromaDB")

    chroma_port: int = Field(default=8000, description="Puerto de ChromaDB", ge=1, le=65535)

    chroma_collection_name: str = Field(
        default="retie_normativa", description="Nombre de la colección en ChromaDB"
    )

    chroma_mode: str = Field(
        default="http",
        description="Modo de conexión a ChromaDB: 'http' (Docker) o 'local' (desarrollo)",
    )

    chroma_persist_dir: str = Field(
        default="/app/data/vector_db",
        description="Directorio de persistencia para ChromaDB en modo local",
    )

    openai_embedding_model: str = Field(
        default="text-embedding-3-small",
        description="Modelo de embeddings de OpenAI para vectorización del RETIE",
    )

    # ========================================================================
    # Data Protection (Ley 1581 - Colombia)
    # ========================================================================

    enable_audit_log: bool = Field(
        default=True,
        description="Habilitar registro de auditoría para cumplimiento normativo",
    )

    data_retention_days: int = Field(
        default=30, description="Días de retención de imágenes analizadas", ge=1, le=365
    )

    # ========================================================================
    # Validators
    # ========================================================================

    @field_validator("openai_api_key")
    @classmethod
    def validate_openai_key(cls, v: str) -> str:
        """
        Valida que la API Key de OpenAI tenga el formato correcto.

        Args:
            v: Valor de la API Key

        Returns:
            str: API Key validada

        Raises:
            ValueError: Si la API Key no tiene el formato esperado
        """
        if not v.startswith("sk-"):
            raise ValueError(
                "OPENAI_API_KEY debe comenzar con 'sk-'. "
                "Obtén tu clave en https://platform.openai.com/api-keys"
            )

        # Validar que no sea el placeholder de ejemplo
        if "your-openai-api-key-here" in v.lower() or "your-key-here" in v.lower():
            raise ValueError(
                "OPENAI_API_KEY no está configurada correctamente. "
                "Reemplaza el placeholder en el archivo .env con una clave real."
            )

        return v

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v: str) -> str:
        """
        Valida que el entorno sea uno de los permitidos.

        Args:
            v: Valor del entorno

        Returns:
            str: Entorno validado

        Raises:
            ValueError: Si el entorno no es válido
        """
        allowed_environments = ["development", "staging", "production"]
        if v.lower() not in allowed_environments:
            raise ValueError(f"ENVIRONMENT debe ser uno de: {', '.join(allowed_environments)}")
        return v.lower()

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        """
        Valida que el nivel de logging sea válido.

        Args:
            v: Nivel de logging

        Returns:
            str: Nivel de logging validado

        Raises:
            ValueError: Si el nivel de logging no es válido
        """
        allowed_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if v.upper() not in allowed_levels:
            raise ValueError(f"LOG_LEVEL debe ser uno de: {', '.join(allowed_levels)}")
        return v.upper()

    # ========================================================================
    # Computed Properties
    # ========================================================================

    @property
    def chroma_url(self) -> str:
        """
        URL completa de conexión a ChromaDB.

        Returns:
            str: URL en formato http://host:port
        """
        return f"http://{self.chroma_host}:{self.chroma_port}"

    @property
    def is_production(self) -> bool:
        """
        Verifica si la aplicación está en modo producción.

        Returns:
            bool: True si está en producción
        """
        return self.environment == "production"

    @property
    def is_development(self) -> bool:
        """
        Verifica si la aplicación está en modo desarrollo.

        Returns:
            bool: True si está en desarrollo
        """
        return self.environment == "development"


# ============================================================================
# Singleton de configuración
# ============================================================================

_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """
    Obtiene la instancia Singleton de configuración.

    Patrón Singleton para evitar recrear la configuración en cada request.

    Returns:
        Settings: Instancia de configuración

    Raises:
        ValueError: Si las variables de entorno requeridas no están configuradas
    """
    global _settings

    if _settings is None:
        try:
            _settings = Settings()
        except Exception as e:
            raise ValueError(
                f"Error al cargar configuración: {str(e)}\n"
                "Verifica que el archivo .env exista y contenga las variables requeridas."
            ) from e

    return _settings


# ============================================================================
# Uso en dependencias de FastAPI
# ============================================================================


def get_settings_dependency() -> Settings:
    """
    Dependency injection para FastAPI.

    Uso:
        @app.get("/some-endpoint")
        async def endpoint(settings: Settings = Depends(get_settings_dependency)):
            # Usar settings.openai_api_key, etc.
            pass

    Returns:
        Settings: Configuración de la aplicación
    """
    return get_settings()
