"""
Registro central de modelos de dominio.

Re-exporta todos los esquemas Pydantic v2 para que los módulos consumidores
importen directamente desde ``app.models`` sin acoplarse a rutas internas
de submódulos. Al agregar un nuevo dominio, registrar sus tipos públicos
aquí y en ``__all__``.
"""
from app.models.producto import (
    ProductoBase,
    ProductoCreate,
    ProductoUpdate,
    ProductoInDB,
    ProductoResponse,
)
from app.models.venta import (
    CanalVenta,
    VentaBase,
    VentaCreate,
    VentaInDB,
    VentaResponse,
    VentaResumenDiario,
)
from app.models.resena import (
    SentimientoTipo,
    ResenaBase,
    ResenaCreate,
    ResenaIAResult,
    ResenaUpdate,
    ResenaInDB,
    ResenaResponse,
)

__all__ = [
    "ProductoBase", "ProductoCreate", "ProductoUpdate", "ProductoInDB", "ProductoResponse",
    "CanalVenta", "VentaBase", "VentaCreate", "VentaInDB", "VentaResponse", "VentaResumenDiario",
    "SentimientoTipo", "ResenaBase", "ResenaCreate", "ResenaIAResult",
    "ResenaUpdate", "ResenaInDB", "ResenaResponse",
]
