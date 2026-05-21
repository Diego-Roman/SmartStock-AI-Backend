"""
Rikka-Inventary :: Punto de entrada de la aplicación FastAPI

Registra todos los routers, middleware global y eventos de ciclo de vida.
La app se lanza con: uvicorn app.main:app --reload
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Motor inteligente de análisis de reseñas con IA "
        "y reabastecimiento predictivo de inventario para e-commerce B2B."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

# ── Middleware ────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict to specific domains in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
from app.routers import resenas

app.include_router(resenas.router, prefix="/api/v1/resenas", tags=["Reseñas"])

# Routers restantes se registran a medida que cada módulo se construye (Paso 5):
# from app.routers import productos, ventas, predictivo
# app.include_router(productos.router, prefix="/api/v1/productos", tags=["Productos"])
# app.include_router(ventas.router,    prefix="/api/v1/ventas",    tags=["Ventas"])
# app.include_router(predictivo.router,prefix="/api/v1/inventario",tags=["Inventario Predictivo"])


# ── Health Check ──────────────────────────────────────────────────────────────
@app.get("/", tags=["Health"], summary="Health check")
async def root() -> dict[str, str]:
    """Confirma que el servicio está activo y retorna metadatos básicos de versión.

    Consumido por balanceadores de carga y health checks de webhooks n8n
    para verificar la disponibilidad del servicio antes de enrutar tráfico.
    Solo retorna datos estáticos; no realiza llamadas a la base de datos ni
    a servicios externos.

    Retorna:
        dict[str, str]: Diccionario con tres claves:
            - ``service``: Nombre de la aplicación desde settings.
            - ``version``: Cadena de versión semántica actual.
            - ``status``: Siempre ``"operational"`` cuando este endpoint responde.
    """
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "status": "operational",
    }
