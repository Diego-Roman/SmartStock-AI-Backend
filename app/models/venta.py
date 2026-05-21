"""
Esquemas Pydantic v2 para el dominio ``ventas``.

Jerarquía de esquemas::

    VentaBase --► VentaCreate        (cuerpo de POST /ventas)
    VentaInDB --► VentaResponse      (respuesta de la API)
    VentaResumenDiario               (agregación usada por el módulo predictivo)
"""

from datetime import date, datetime
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CanalVenta(str, Enum):
    """Canales de venta disponibles para una transacción.

    Hereda de ``str`` para serializar los valores del enum directamente sin
    acceder explícitamente a ``.value`` y para mantener sincronía con el
    ENUM ``canal_venta`` de PostgreSQL.

    Debe permanecer sincronizado con el ENUM ``canal_venta`` definido en
    PostgreSQL; agregar un valor aquí sin la migración correspondiente causará
    fallos en los inserts en tiempo de ejecución.

    Atributos:
        WEB: Compra directa en la tienda online.
        MARKETPLACE: Compra a través de un marketplace de terceros (ej. MercadoLibre).
        B2B: Transacción mayorista entre empresas.
        POS: Transacción en terminal de punto de venta en tienda física.
        API: Compra programática via integración backend-to-backend.
    """

    WEB = "web"
    MARKETPLACE = "marketplace"
    B2B = "b2b"
    POS = "pos"
    API = "api"


class VentaBase(BaseModel):
    """Campos validados compartidos para el dominio de ventas.

    Atributos:
        producto_id (UUID): Clave foránea al producto vendido. La base de datos
            impone integridad referencial via FK en la tabla ``ventas``.
        cantidad (int): Número de unidades vendidas en esta transacción.
            Debe ser > 0; filas con cantidad cero representan errores de datos,
            no cancelaciones.
        fecha_venta (date): Fecha calendario en que ocurrió la venta.
            Por defecto hoy para simplificar la ingesta en tiempo real.
        canal (CanalVenta): Canal de venta a través del cual se realizó la
            transacción. Por defecto ``web``.
        precio_unitario (float): Precio de venta por unidad en el momento de la
            transacción en USD. Almacenado como registro histórico inmutable;
            cambios en ``productos.precio_venta`` no afectan retroactivamente
            las filas de ventas existentes.
        order_ref (Optional[str]): Identificador de pedido externo de la
            plataforma de e-commerce (ej. ``'ORD-20240518-7823'``). Usado para
            trazabilidad entre sistemas.
        notas (Optional[str]): Notas internas de la transacción. Opcional.
    """

    producto_id: UUID = Field(
        ...,
        description="Foreign key to the sold product.",
    )
    cantidad: int = Field(
        ...,
        gt=0,
        description="Number of units sold in this transaction.",
    )
    fecha_venta: date = Field(
        default_factory=date.today,
        description="Date the sale occurred (YYYY-MM-DD).",
    )
    canal: CanalVenta = Field(
        default=CanalVenta.WEB,
        description="Sales channel through which the transaction was made.",
    )
    precio_unitario: float = Field(
        ...,
        ge=0.0,
        description="Unit selling price at the time of transaction (immutable historical record).",
    )
    order_ref: Optional[str] = Field(
        default=None,
        max_length=255,
        description="External order ID from the e-commerce platform (for traceability).",
        examples=["ORD-20240518-7823"],
    )
    notas: Optional[str] = Field(
        default=None,
        description="Internal transaction notes.",
    )


class VentaCreate(VentaBase):
    """Cuerpo de la petición para ``POST /ventas``.

    Hereda todos los campos y validadores de ``VentaBase`` sin modificación.
    Se define como clase separada para permitir campos futuros de solo escritura
    sin afectar el esquema base ni los esquemas de respuesta.
    """

    pass


class VentaInDB(VentaBase):
    """Representación completa del registro en base de datos.

    Atributos:
        id (UUID): Clave primaria generada por la base de datos.
        created_at (datetime): Timestamp UTC de inserción de la fila.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime


class VentaResponse(VentaInDB):
    """Respuesta pública de la API para una transacción de venta individual.

    Extiende ``VentaInDB`` con ``total_venta``, un campo calculado de
    conveniencia que evita la multiplicación redundante en el lado del cliente.
    """

    @property
    def total_venta(self) -> float:
        """Calcula el valor total de la transacción.

        ``precio_unitario`` se almacena en el momento de la venta (no el
        precio actual del producto), por lo que este cálculo siempre refleja
        el ingreso real de la transacción histórica.

        Retorna:
            float: ``cantidad * precio_unitario``, redondeado a dos decimales.
        """
        return round(self.cantidad * self.precio_unitario, 2)


class VentaResumenDiario(BaseModel):
    """Proyección de ventas diarias agregadas por producto.

    Producido por consultas ``GROUP BY (producto_id, fecha_venta)`` y consumido
    exclusivamente por el servicio de reabastecimiento predictivo para calcular
    la velocidad de ventas (unidades por día) por producto.

    Atributos:
        producto_id (UUID): Producto que se está resumiendo.
        fecha_venta (date): Fecha calendario de la ventana de agregación.
        total_unidades (int): Suma de ``cantidad`` en todas las transacciones
            para este producto en esta fecha.
        total_ingresos (float): Suma de ``cantidad * precio_unitario`` para
            todas las transacciones de este producto en esta fecha.
    """

    producto_id: UUID
    fecha_venta: date
    total_unidades: int = Field(ge=0)
    total_ingresos: float = Field(ge=0.0)
