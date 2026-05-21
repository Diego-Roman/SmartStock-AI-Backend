"""
Router de análisis de reseñas.

``POST /api/v1/resenas/analizar``
    Llama al servicio de IA y persiste la reseña junto con el resultado del
    análisis en Supabase. Si la llamada a la IA falla, la reseña cruda se
    guarda igualmente con ``procesado=False`` y ``error_procesamiento`` poblado.
"""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from supabase import Client

from app.database import get_supabase
from app.models.resena import ResenaCreate, ResenaInDB
from app.services.ai_service import analizar_resena

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/analizar",
    response_model=ResenaInDB,
    status_code=status.HTTP_201_CREATED,
    summary="Analiza una reseña con IA y la persiste en Supabase",
    description=(
        "Recibe el texto de una reseña de cliente, extrae sentimiento, "
        "queja principal y urgencia mediante IA, y guarda el resultado completo. "
        "Si la IA falla, la reseña se persiste igualmente con `procesado=false`."
    ),
)
def analizar_y_guardar_resena(
    resena: ResenaCreate,
    db: Client = Depends(get_supabase),
) -> ResenaInDB:
    """Analiza una reseña de cliente con el LLM y persiste el resultado.

    La operación se divide en dos pasos independientes para que un fallo
    transitorio del LLM nunca cause pérdida de datos: la reseña siempre
    se escribe en almacenamiento, ya sea con resultados del análisis
    (``procesado=True``) o con el mensaje de error crudo
    (``procesado=False``, ``error_procesamiento`` poblado).

    Args:
        resena (ResenaCreate): Payload de reseña validado desde el cuerpo de
            la petición. Debe incluir ``producto_id``, ``texto`` y ``rating``.
        db (Client): Cliente Supabase inyectado. Provisto por la dependencia
            FastAPI ``get_supabase``.

    Retorna:
        ResenaInDB: El registro insertado en la base de datos, incluyendo los
            campos ``id`` y ``created_at`` generados por el servidor. Si el paso
            del LLM falló, ``procesado`` es False y ``error_procesamiento``
            contiene el mensaje de la excepción.

    Lanza:
        HTTPException (422): Si ``producto_id`` viola una restricción de clave
            foránea (el producto referenciado no existe en la tabla ``productos``).
        HTTPException (503): Si el insert en Supabase falla por cualquier razón
            distinta a una violación de clave foránea.
        HTTPException (500): Si Supabase retorna un payload ``data`` vacío tras
            un insert nominalmente exitoso.
    """
    # ── 1. Análisis de IA (no bloquea el guardado si falla) ───────────────────
    ia_result = None
    error_msg: str | None = None

    try:
        ia_result = analizar_resena(resena.texto)
    except Exception as exc:
        logger.warning("IA analysis failed — review will be stored unprocessed: %s", exc)
        error_msg = str(exc)

    # ── 2. Construir payload para Supabase ────────────────────────────────────
    payload: dict = {
        "producto_id": str(resena.producto_id),
        "texto": resena.texto,
        "rating": resena.rating,
        "autor": resena.autor,
        "fuente": resena.fuente or "api",
        "procesado": ia_result is not None,
        "error_procesamiento": error_msg,
        "procesado_at": datetime.now(timezone.utc).isoformat() if ia_result else None,
    }

    if ia_result:
        payload.update(
            {
                "sentimiento": ia_result.sentimiento.value,
                "queja_principal": ia_result.queja_principal,
                "resumen_ia": ia_result.resumen_ia,
                "tokens_usados": ia_result.tokens_usados,
                "modelo_ia": ia_result.modelo_ia,
            }
        )

    # ── 3. Insertar en Supabase ───────────────────────────────────────────────
    try:
        result = db.table("reseñas").insert(payload).execute()
    except Exception as exc:
        exc_repr = repr(exc)
        print(
            f"\n[SUPABASE INSERT ERROR]\n"
            f"  type : {type(exc).__name__}\n"
            f"  str  : {exc}\n"
            f"  repr : {exc_repr}\n"
        )
        logger.error("Supabase insert failed: %r", exc)

        # PostgreSQL FK violation code 23503 — producto_id no existe
        if "23503" in exc_repr or "foreign key" in exc_repr.lower():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"El producto_id '{resena.producto_id}' no existe en la base de datos.",
            ) from exc

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo guardar la reseña en la base de datos.",
        ) from exc

    if not result.data:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="La base de datos no devolvió el registro insertado.",
        )

    return ResenaInDB(**result.data[0])
