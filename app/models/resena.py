"""
Esquemas Pydantic v2 para el dominio ``reseñas``.

Ciclo de vida de una reseña::

    1. Recibida via POST  -> procesado=False, sentimiento=None
    2. Analizada por IA   -> procesado=True,  sentimiento=<SentimientoTipo>
    3. Expuesta via GET   -> ResenaResponse (incluye todos los metadatos de IA)
"""

from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SentimientoTipo(str, Enum):
    """Categorías de sentimiento retornadas por el análisis del LLM.

    Hereda de ``str`` para que los valores del enum se serialicen directamente
    a su representación de cadena sin acceder explícitamente a ``.value``,
    lo que simplifica la serialización JSON y las escrituras en la base de datos.

    Debe permanecer sincronizado con el ENUM ``sentimiento_tipo`` definido en
    PostgreSQL; agregar un valor aquí sin la migración correspondiente causará
    fallos en los inserts en tiempo de ejecución.

    Atributos:
        POSITIVO: La reseña expresa satisfacción o elogio.
        NEGATIVO: La reseña expresa insatisfacción o queja.
        NEUTRAL: La reseña es informativa o ambigua en tono.
    """

    POSITIVO = "Positivo"
    NEGATIVO = "Negativo"
    NEUTRAL = "Neutral"


class ResenaBase(BaseModel):
    """Campos validados compartidos que representan la entrada de una reseña de cliente.

    Atributos:
        producto_id (UUID): Clave foránea al producto reseñado en la tabla
            ``productos``. La integridad referencial es impuesta por la FK en BD.
        texto (str): Texto completo de la reseña. Mínimo 5 caracteres; los
            espacios iniciales y finales son eliminados por ``sanitizar_texto``.
        rating (int): Puntuación del cliente de 1 (peor) a 5 (mejor).
        autor (Optional[str]): Nombre o alias del autor de la reseña. Opcional.
        fuente (Optional[str]): Plataforma de origen de la reseña (ej. ``'amazon'``,
            ``'shopify'``, ``'api'``). Por defecto ``'api'``.
    """

    producto_id: UUID = Field(
        ...,
        description="Foreign key to the reviewed product.",
    )
    texto: str = Field(
        ...,
        min_length=5,
        description="Full text of the customer review.",
        examples=["La batería dura muy poco, me decepcionó bastante."],
    )
    rating: int = Field(
        ...,
        ge=1,
        le=5,
        description="Customer score from 1 (terrible) to 5 (excellent).",
    )
    autor: Optional[str] = Field(
        default=None,
        max_length=255,
        description="Author name or alias.",
    )
    fuente: Optional[str] = Field(
        default="api",
        max_length=100,
        description="Review origin platform: 'amazon', 'shopify', 'api', etc.",
        examples=["amazon"],
    )

    @field_validator("texto")
    @classmethod
    def sanitizar_texto(cls, v: str) -> str:
        """Elimina espacios extremos y rechaza contenido de solo espacios en blanco.

        Las reseñas de solo espacios en blanco pasarían la restricción
        ``min_length=5`` sin esta verificación (cinco espacios satisfacen el
        requisito de longitud), por lo que el strip-and-check explícito es
        necesario.

        Args:
            v (str): Texto crudo de la reseña proporcionado por el llamador.

        Retorna:
            str: Texto de la reseña con espacios iniciales y finales eliminados.

        Lanza:
            ValueError: Si el texto está vacío o contiene solo espacios en
                blanco después del strip.
        """
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("El texto de la reseña no puede ser únicamente espacios en blanco.")
        return cleaned


class ResenaCreate(ResenaBase):
    """Cuerpo de la petición para ``POST /resenas``.

    Hereda todos los campos y validadores de ``ResenaBase`` sin modificación.
    Se mantiene como tipo distinto para permitir campos futuros de solo
    escritura sin afectar el esquema base ni los esquemas de respuesta.
    """

    pass


class ResenaIAResult(BaseModel):
    """Salida estructurada del paso de análisis del LLM.

    Objeto de transferencia interno producido por ``ai_service.analizar_resena``
    y consumido por el router de reseñas para poblar la tabla ``reseñas``.
    Nunca se serializa directamente a una respuesta de la API.

    Atributos:
        sentimiento (SentimientoTipo): Sentimiento clasificado de la reseña.
        queja_principal (Optional[str]): Descripción corta de la queja principal
            extraída por el LLM. None cuando no hay queja presente.
        resumen_ia (Optional[str]): Resumen generado por el LLM o metadatos
            estructurados adicionales (actualmente almacena la etiqueta de urgencia).
        tokens_usados (Optional[int]): Total de tokens consumidos por la llamada
            al LLM. Almacenado para auditoría de costos y alertas de presupuesto.
        modelo_ia (Optional[str]): Identificador exacto del modelo usado para el
            análisis (ej. ``'google/gemini-2.5-pro'``). Registrado para habilitar
            auditorías de reproducibilidad y comparaciones de drift del modelo.
    """

    sentimiento: SentimientoTipo
    queja_principal: Optional[str] = Field(
        default=None,
        description="Main complaint extracted from the review (e.g., 'falla de batería').",
    )
    resumen_ia: Optional[str] = Field(
        default=None,
        description="Optional LLM-generated summary of the review.",
    )
    tokens_usados: Optional[int] = Field(
        default=None,
        ge=0,
        description="Total tokens consumed by the LLM call (for cost auditing).",
    )
    modelo_ia: Optional[str] = Field(
        default=None,
        description="Exact model ID used for the analysis (e.g., 'google/gemma-3-27b-it').",
    )


class ResenaUpdate(BaseModel):
    """Esquema de actualización interno aplicado tras completar el análisis del LLM.

    No se expone como endpoint público. Se usa exclusivamente para la
    escritura de vuelta servicio-a-BD después de que el LLM retorna su
    resultado. Todos los campos son opcionales para soportar actualizaciones
    parciales (ej. escribir solo el estado de error cuando la llamada al LLM falla).

    Atributos:
        sentimiento (Optional[SentimientoTipo]): Valor de sentimiento actualizado.
        queja_principal (Optional[str]): Texto de queja extraído.
        resumen_ia (Optional[str]): Resumen del LLM o metadatos de urgencia.
        tokens_usados (Optional[int]): Conteo de tokens para seguimiento de costos.
        modelo_ia (Optional[str]): Identificador del modelo usado en este análisis.
        procesado (Optional[bool]): True cuando el análisis del LLM fue exitoso.
        error_procesamiento (Optional[str]): Mensaje de error si el LLM falló.
        procesado_at (Optional[datetime]): Timestamp UTC del análisis exitoso.
    """

    sentimiento: Optional[SentimientoTipo] = None
    queja_principal: Optional[str] = None
    resumen_ia: Optional[str] = None
    tokens_usados: Optional[int] = Field(default=None, ge=0)
    modelo_ia: Optional[str] = None
    procesado: Optional[bool] = None
    error_procesamiento: Optional[str] = None
    procesado_at: Optional[datetime] = None


class ResenaInDB(ResenaBase):
    """Representación completa del registro en base de datos, incluyendo todos los campos de IA.

    Retornado por el router tras la inserción exitosa. Los campos de IA
    permanecen en None hasta que el paso de análisis del LLM se complete;
    los llamadores deben verificar ``procesado`` para determinar si el
    análisis ya se ejecutó.

    Atributos:
        id (UUID): Clave primaria generada por la base de datos.
        sentimiento (Optional[SentimientoTipo]): Sentimiento clasificado.
            None hasta que ``procesado`` sea True.
        queja_principal (Optional[str]): Texto de la queja principal.
            None hasta que ``procesado`` sea True.
        resumen_ia (Optional[str]): Resumen del LLM. None hasta que ``procesado`` sea True.
        tokens_usados (Optional[int]): Costo en tokens de la llamada al LLM.
        modelo_ia (Optional[str]): Modelo usado para el análisis.
        procesado (bool): False en la inserción; True tras análisis exitoso del LLM.
        error_procesamiento (Optional[str]): Poblado cuando el análisis del LLM falla;
            None en caso de éxito.
        created_at (datetime): Timestamp UTC de inserción de la fila.
        procesado_at (Optional[datetime]): Timestamp UTC del análisis exitoso.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID

    # ── IA analysis results (None until processed) ────────────────────────────
    sentimiento: Optional[SentimientoTipo] = None
    queja_principal: Optional[str] = None
    resumen_ia: Optional[str] = None
    tokens_usados: Optional[int] = None
    modelo_ia: Optional[str] = None

    # ── Processing control ────────────────────────────────────────────────────
    procesado: bool = False
    error_procesamiento: Optional[str] = None

    created_at: datetime
    procesado_at: Optional[datetime] = None


class ResenaResponse(ResenaInDB):
    """Respuesta pública de la API para una reseña individual.

    Extiende ``ResenaInDB`` con ``es_critica``, una señal de escalamiento
    calculada consumida por flujos de trabajo de n8n para determinar si se
    requiere una acción de soporte al cliente de alta prioridad.
    """

    @property
    def es_critica(self) -> bool:
        """Determina si esta reseña requiere escalamiento inmediato.

        Combina sentimiento y rating para identificar quejas de alta prioridad.
        El sentimiento negativo por sí solo no garantiza el escalamiento; el
        umbral de rating <= 2 filtra la insatisfacción leve de los casos que
        genuinamente requieren intervención.

        Retorna:
            bool: True cuando el sentimiento es ``NEGATIVO`` y el rating es 1 o 2.
        """
        return self.sentimiento == SentimientoTipo.NEGATIVO and self.rating <= 2
