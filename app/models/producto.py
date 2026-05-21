"""
Esquemas Pydantic v2 para el dominio ``productos``.

Jerarquía de esquemas::

    ProductoBase --► ProductoCreate   (cuerpo de POST /productos)
                 --► ProductoUpdate   (cuerpo de PATCH /productos/{id} — todos los campos opcionales)
    ProductoInDB --► ProductoResponse (respuesta de la API, incluye propiedades calculadas)
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ProductoBase(BaseModel):
    """Campos validados compartidos entre esquemas de entrada y salida.

    Atributos:
        nombre (str): Nombre comercial del producto. Entre 2 y 255 caracteres.
        sku (str): Unidad de mantenimiento de inventario. Único, normalizado a
            mayúsculas en validación. Entre 3 y 100 caracteres.
        descripcion (Optional[str]): Descripción detallada del producto. Opcional.
        stock_actual (int): Unidades disponibles en almacén en este momento.
            Debe ser >= 0.
        stock_minimo_seguridad (int): Buffer de seguridad por debajo del cual
            se dispara una alerta de reabastecimiento. Debe ser >= 0.
        tiempo_entrega_dias (int): Días de lead time del proveedor. El módulo
            predictivo lo usa para calcular el punto de reorden. Debe ser > 0.
        punto_reorden (int): Umbral calculado por el módulo predictivo.
            Se inicializa en 0 y se actualiza automáticamente.
        proveedor_nombre (Optional[str]): Nombre del proveedor. Opcional.
        proveedor_email (Optional[str]): Email de contacto del proveedor. Opcional.
        precio_costo (float): Costo de adquisición por unidad en USD. Debe ser >= 0.
        precio_venta (float): Precio de venta al público en USD. Debe ser >= 0.
            No puede ser inferior a ``precio_costo`` cuando ambos son positivos.
    """

    # ── Identificación ────────────────────────────────────────────────────────
    nombre: str = Field(
        ...,
        min_length=2,
        max_length=255,
        description="Nombre comercial del producto.",
        examples=["Auriculares BT Pro X1"],
    )
    sku: str = Field(
        ...,
        min_length=3,
        max_length=100,
        description="Stock-keeping unit único e inmutable del producto.",
        examples=["SKU-001"],
    )
    descripcion: Optional[str] = Field(
        default=None,
        description="Descripción detallada del producto.",
    )

    # ── Inventario ────────────────────────────────────────────────────────────
    stock_actual: int = Field(
        default=0,
        ge=0,
        description="Unidades disponibles en almacén en este momento.",
    )
    stock_minimo_seguridad: int = Field(
        default=5,
        ge=0,
        description="Buffer mínimo de seguridad antes de disparar una alerta.",
    )
    tiempo_entrega_dias: int = Field(
        default=7,
        gt=0,
        description="Días que tarda el proveedor en entregar desde la orden.",
    )
    punto_reorden: int = Field(
        default=0,
        ge=0,
        description="Umbral calculado por el módulo predictivo; se actualiza automáticamente.",
    )

    # ── Proveedor ─────────────────────────────────────────────────────────────
    proveedor_nombre: Optional[str] = Field(default=None, max_length=255)
    proveedor_email: Optional[str] = Field(default=None, max_length=255)

    # ── Financiero ────────────────────────────────────────────────────────────
    precio_costo: float = Field(
        default=0.0,
        ge=0.0,
        description="Costo de adquisición por unidad en USD.",
    )
    precio_venta: float = Field(
        default=0.0,
        ge=0.0,
        description="Precio de venta al público en USD.",
    )

    @field_validator("sku")
    @classmethod
    def normalizar_sku(cls, v: str) -> str:
        """Normaliza el SKU a su forma canónica: mayúsculas sin espacios extremos.

        La normalización ocurre en el momento de ingesta para que las
        comparaciones y búsquedas en todo el sistema sean insensibles a
        mayúsculas por construcción, sin necesitar ``UPPER()`` en cada consulta.

        Args:
            v (str): Valor de SKU crudo proporcionado por el llamador.

        Retorna:
            str: SKU con espacios iniciales/finales eliminados y todos los
                caracteres convertidos a mayúsculas.
        """
        return v.strip().upper()

    @model_validator(mode="after")
    def validar_margen(self) -> "ProductoBase":
        """Rechaza configuraciones donde el precio de venta sea menor al costo.

        Se aplica a nivel de esquema, no en la capa de base de datos, para
        que los productos con margen negativo nunca se escriban en almacenamiento
        independientemente de qué router o servicio dispare la validación.

        Retorna:
            ProductoBase: La instancia validada, retornada sin cambios si la
                restricción pasa.

        Lanza:
            ValueError: Si ``precio_venta`` es menor que ``precio_costo``
                cuando ambos campos son estrictamente positivos.
        """
        if self.precio_venta > 0 and self.precio_costo > 0:
            if self.precio_venta < self.precio_costo:
                raise ValueError(
                    f"precio_venta ({self.precio_venta}) no puede ser menor "
                    f"que precio_costo ({self.precio_costo})."
                )
        return self


class ProductoCreate(ProductoBase):
    """Cuerpo de la petición para ``POST /productos``.

    Hereda todos los campos y validadores de ``ProductoBase`` sin modificación.
    Se define como clase separada para permitir divergencia futura (ej. campos
    de solo escritura) sin romper el esquema base.
    """

    pass


class ProductoUpdate(BaseModel):
    """Cuerpo de la petición para ``PATCH /productos/{id}``.

    Todos los campos son opcionales; solo los campos proporcionados se
    escriben en la base de datos (semántica de actualización parcial).
    Omitir un campo deja el valor almacenado intacto, que es el
    comportamiento esperado de PATCH frente a PUT.

    Atributos:
        nombre (Optional[str]): Nuevo nombre del producto. 2-255 caracteres.
        descripcion (Optional[str]): Descripción actualizada.
        stock_actual (Optional[int]): Nuevo conteo de stock. Debe ser >= 0.
        stock_minimo_seguridad (Optional[int]): Nuevo buffer de seguridad.
        tiempo_entrega_dias (Optional[int]): Nuevo lead time en días.
        punto_reorden (Optional[int]): Override manual del umbral de reorden.
        proveedor_nombre (Optional[str]): Nombre del proveedor actualizado.
        proveedor_email (Optional[str]): Email del proveedor actualizado.
        precio_costo (Optional[float]): Costo de adquisición actualizado en USD.
        precio_venta (Optional[float]): Precio de venta actualizado en USD.
        activo (Optional[bool]): Flag de borrado lógico. False desactiva el producto.
    """

    nombre: Optional[str] = Field(default=None, min_length=2, max_length=255)
    descripcion: Optional[str] = None
    stock_actual: Optional[int] = Field(default=None, ge=0)
    stock_minimo_seguridad: Optional[int] = Field(default=None, ge=0)
    tiempo_entrega_dias: Optional[int] = Field(default=None, gt=0)
    punto_reorden: Optional[int] = Field(default=None, ge=0)
    proveedor_nombre: Optional[str] = Field(default=None, max_length=255)
    proveedor_email: Optional[str] = Field(default=None, max_length=255)
    precio_costo: Optional[float] = Field(default=None, ge=0.0)
    precio_venta: Optional[float] = Field(default=None, ge=0.0)
    activo: Optional[bool] = None


class ProductoInDB(ProductoBase):
    """Representación completa del registro en base de datos, incluyendo campos generados por el servidor.

    Usado internamente al leer filas desde Supabase. Nunca se envía
    directamente a los clientes de la API; ``ProductoResponse`` es el
    equivalente público.

    Atributos:
        id (UUID): Clave primaria generada por la base de datos.
        activo (bool): Flag de borrado lógico. Por defecto True.
        created_at (datetime): Timestamp UTC de inserción de la fila.
        updated_at (datetime): Timestamp UTC de la última modificación,
            mantenido por un trigger de base de datos.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    activo: bool = True
    created_at: datetime
    updated_at: datetime


class ProductoResponse(ProductoInDB):
    """Esquema de respuesta pública de la API.

    Extiende ``ProductoInDB`` con métricas de negocio calculadas en tiempo
    de serialización. No requiere consultas adicionales a la base de datos
    porque todos los inputs ya están presentes en el registro base.

    Atributos:
        margen_bruto_pct (float): Porcentaje de margen bruto calculado.
        necesita_reabastecimiento (bool): Señal de reabastecimiento calculada.
    """

    @property
    def margen_bruto_pct(self) -> float:
        """Calcula el margen bruto como porcentaje sobre el precio de venta.

        Expresado como ``(venta - costo) / venta * 100``. Retorna 0.0 cuando
        ``precio_venta`` es cero para evitar división por cero; los llamadores
        deben interpretar 0.0 como indefinido, no como un producto de margen nulo.

        Retorna:
            float: Porcentaje de margen bruto redondeado a dos decimales.
        """
        if self.precio_venta == 0:
            return 0.0
        return round((self.precio_venta - self.precio_costo) / self.precio_venta * 100, 2)

    @property
    def necesita_reabastecimiento(self) -> bool:
        """Indica si el producto ha alcanzado o caído por debajo de su punto de reorden.

        El punto de reorden es mantenido por el módulo predictivo y contempla
        el lead time del proveedor y el stock de seguridad. Un resultado True
        debe disparar un flujo de compras en el sistema upstream.

        Retorna:
            bool: True cuando ``stock_actual`` es igual o menor a ``punto_reorden``.
        """
        return self.stock_actual <= self.punto_reorden
