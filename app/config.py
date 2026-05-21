"""
Configuración de la aplicación cargada desde variables de entorno.

Usa pydantic-settings para settings tipados y validados con parseo
automático del archivo .env. Una instancia cacheada única es compartida
en toda la aplicación.
"""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración central de Rikka-Inventary.

    Todos los valores se inyectan desde variables de entorno o el archivo
    .env. Los campos sin valor por defecto son obligatorios; la app lanza
    ``ValidationError`` al arrancar si alguno falta, evitando así
    configuraciones silenciosas incorrectas en producción.

    Atributos:
        app_name (str): Nombre legible del servicio, visible en los docs
            de FastAPI (``/docs``).
        app_version (str): Cadena de versión semántica.
        debug (bool): Activa el logging detallado. Debe ser False en producción.
        supabase_url (str): URL completa del proyecto en Supabase
            (Settings > API > Project URL). Ejemplo: ``https://<ref>.supabase.co``.
        supabase_service_role_key (str): JWT de service_role que bypasea RLS
            y otorga acceso total a la base de datos. Nunca exponer al
            frontend ni a ningún cliente público.
        openrouter_api_key (str): Token Bearer para la API de OpenRouter.
        openrouter_base_url (str): URL base del endpoint v1 de OpenRouter.
            Solo cambiar si se usa un proxy intermedio.
        openrouter_model (str): Identificador completo del modelo enviado en
            cada petición de completado (ej. ``google/gemini-2.5-pro``).
        openrouter_site_url (str): URL referente enviada a OpenRouter para
            atribuir el uso en su panel de analíticas.
        openrouter_site_name (str): Nombre de la aplicación enviado en la
            cabecera ``X-Title``.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ───────────────────────────────────────────────────────────
    app_name: str = "Rikka-Inventary"
    app_version: str = "0.1.0"
    debug: bool = False

    # ── Supabase ──────────────────────────────────────────────────────────────
    supabase_url: str
    supabase_service_role_key: str

    # ── OpenRouter (compatible con el SDK de openai via base_url) ─────────────
    openrouter_api_key: str
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "google/gemma-3-27b-it"
    openrouter_site_url: str = "https://rikka-inventary.app"
    openrouter_site_name: str = "Rikka-Inventary"


@lru_cache
def get_settings() -> Settings:
    """Retorna la instancia singleton de Settings para toda la aplicación.

    El decorador ``@lru_cache`` garantiza que el archivo .env se parsea
    exactamente una vez por vida del proceso, haciendo esta función segura
    como dependencia de FastAPI sin incurrir en I/O por cada petición.

    Retorna:
        Settings: Objeto de configuración validado y completamente poblado.

    Lanza:
        pydantic.ValidationError: Si alguna variable de entorno obligatoria
            falta o falla la coerción de tipos.
    """
    return Settings()


settings: Settings = get_settings()
