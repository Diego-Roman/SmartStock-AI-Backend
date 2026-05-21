"""
Servicio de análisis de IA usando OpenRouter via el SDK compatible con OpenAI.

Llama al LLM configurado para extraer datos estructurados de sentimiento desde
el texto libre de una reseña de cliente. Retorna un ``ResenaIAResult`` validado
con tres campos: ``sentimiento``, ``queja_principal`` y ``urgencia``
(almacenado en ``resumen_ia``).
"""

import json
import logging
import re

from openai import OpenAI, OpenAIError

from app.config import settings
from app.models.resena import ResenaIAResult, SentimientoTipo

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "Eres un analizador de reseñas de clientes para e-commerce. "
    "Tu única tarea es analizar el texto recibido y devolver EXCLUSIVAMENTE "
    "un objeto JSON válido, sin texto adicional, sin bloques markdown, sin explicaciones.\n\n"
    "El JSON debe contener exactamente estas tres claves:\n"
    '{\n'
    '  "sentimiento": "<Positivo|Negativo|Neutral>",\n'
    '  "queja_principal": "<texto corto describiendo la queja, o null si no hay queja>",\n'
    '  "urgencia": "<Alta|Media|Baja>"\n'
    '}\n\n'
    "Reglas de urgencia:\n"
    "- Alta: cliente muy insatisfecho, menciona devolución, fraude o riesgo de seguridad.\n"
    "- Media: queja clara pero sin consecuencias inmediatas.\n"
    "- Baja: comentario menor o reseña positiva/neutral."
)

_SENTIMIENTO_ALIASES: dict[str, str] = {
    "positivo": "Positivo",
    "negativo": "Negativo",
    "neutral":  "Neutral",
}

_URGENCIA_ALIASES: dict[str, str] = {
    "alta":  "Alta",
    "media": "Media",
    "baja":  "Baja",
}


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def _extract_json(text: str) -> str:
    """Elimina prosa y fencing de Markdown alrededor del bloque JSON.

    Estrategia en orden de prioridad:
    1. Bloques con fencing `` ```json ... ``` `` o `` ``` ... ``` ``.
    2. Par ``{ ... }`` más externo encontrado por escaneo de caracteres.
    3. Texto original — permite que ``json.loads`` exponga el error real.

    Se usa ``.*`` greedy (no ``.*?``) combinado con ``re.DOTALL`` para capturar
    correctamente el bloque completo hasta el último ``}``, evitando que la
    versión no-greedy se detenga en el primer ``}`` encontrado en JSONs
    multi-línea.

    Args:
        text (str): Contenido crudo de la respuesta del LLM, que puede
            contener fencing de Markdown, preámbulos o comentarios finales.

    Retorna:
        str: El contenido ``{...}`` extraído con comas finales eliminadas,
            listo para ``json.loads``. Si no se encuentra ningún bloque JSON,
            retorna ``text`` sin cambios para que ``json.loads`` exponga el
            error real.
    """
    # Strip de BOM y espacios extremos que algunos modelos emiten
    text = text.strip().lstrip("﻿")

    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fenced:
        candidate = fenced.group(1).strip()
    else:
        start = text.find("{")
        end   = text.rfind("}")
        if start != -1 and end > start:
            candidate = text[start : end + 1]
        else:
            return text

    # Las comas finales antes de } o ] son un error común en salidas de LLMs;
    # json.loads de Python no las tolera, a diferencia de algunos parsers JS
    candidate = re.sub(r",\s*([}\]])", r"\1", candidate)
    return candidate


def _normalize(value: str | None, aliases: dict[str, str], fallback: str) -> str:
    """Busca el valor canónico en el diccionario de alias con insensibilidad a mayúsculas.

    Centraliza la normalización para que los valores devueltos por el LLM en
    cualquier capitalización (ej. ``"POSITIVO"``, ``"positivo"``) sean aceptados
    sin lanzar excepciones de validación.

    Args:
        value (str | None): Valor crudo devuelto por el LLM. Puede ser None
            si la clave estaba ausente en el JSON parseado.
        aliases (dict[str, str]): Diccionario de forma ``{valor_en_minúsculas: valor_canónico}``.
        fallback (str): Valor canónico a retornar cuando ``value`` es None o
            no se encuentra en ``aliases``.

    Retorna:
        str: El valor canónico correspondiente, o ``fallback`` si no hay coincidencia.
    """
    if value is None:
        return fallback
    return aliases.get(value.strip().lower(), fallback)


def _build_client() -> OpenAI:
    """Construye y retorna un cliente OpenAI configurado para el endpoint de OpenRouter.

    Las cabeceras ``HTTP-Referer`` y ``X-Title`` son requeridas por OpenRouter
    para atribuir el uso a la aplicación en su panel de analíticas y facturación.

    Retorna:
        OpenAI: Cliente instanciado apuntando a ``settings.openrouter_base_url``
            con las cabeceras de identificación correctas.
    """
    return OpenAI(
        api_key=settings.openrouter_api_key,
        base_url=settings.openrouter_base_url,
        default_headers={
            "HTTP-Referer": settings.openrouter_site_url,
            "X-Title":      settings.openrouter_site_name,
        },
    )


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------

def analizar_resena(texto: str) -> ResenaIAResult:
    """Envía el texto al LLM configurado y retorna un ``ResenaIAResult`` validado.

    El flujo completo es: llamada HTTP a OpenRouter -> parseo del JSON crudo ->
    normalización de valores -> construcción del objeto de resultado tipado.
    Cualquier fallo en esta cadena se propaga como excepción para que el router
    lo capture y persista la reseña en estado no-procesado.

    Args:
        texto (str): Texto completo de la reseña del cliente a analizar.

    Retorna:
        ResenaIAResult: Objeto con ``sentimiento``, ``queja_principal``,
            ``resumen_ia`` (contiene la etiqueta de urgencia), ``tokens_usados``
            y ``modelo_ia`` poblados.

    Lanza:
        OpenAIError: Cuando la llamada a la API de OpenRouter falla (timeout,
            autenticación inválida, rate limit, etc.).
        ValueError: Cuando el modelo retorna JSON no parseable o incompleto,
            es decir, sin las claves ``sentimiento`` o ``urgencia``.
    """
    client = _build_client()

    # --- Llamada al LLM -----------------------------------------------------------
    try:
        response = client.chat.completions.create(
            model=settings.openrouter_model,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user",   "content": texto},
            ],
            temperature=0,
            max_tokens=256,
            response_format={"type": "json_object"},
        )
    except OpenAIError as exc:
        logger.error("OpenRouter API error: %s", exc)
        raise

    # --- Guard de contenido vacío --------------------------------------------------
    raw_content: str | None = response.choices[0].message.content
    if not raw_content or not raw_content.strip():
        raise ValueError("El modelo devolvió contenido vacío.")

    logger.debug("LLM raw response (%d chars): %r", len(raw_content), raw_content)

    # --- Extracción y parseo del JSON ---------------------------------------------
    json_text = _extract_json(raw_content)

    try:
        data = json.loads(json_text)
    except json.JSONDecodeError as exc:
        print(
            f"\n[AI SERVICE - JSON PARSE ERROR]\n"
            f"  error    : {exc}\n"
            f"  extracted: {json_text!r}\n"
            f"  full raw : {raw_content!r}\n"
        )
        logger.error(
            "JSON decode failed.\n"
            "  error   : %s\n"
            "  extracted: %r\n"
            "  full raw : %r",
            exc, json_text, raw_content,
        )
        raise ValueError(
            f"Respuesta de IA no es JSON válido: {exc}\n"
            f"Fragmento extraído: {json_text!r}"
        ) from exc

    # --- Validación de campos requeridos -----------------------------------------
    missing = [k for k in ("sentimiento", "urgencia") if k not in data]
    if missing:
        logger.error(
            "LLM JSON missing required keys %s.\n  parsed data: %r\n  full raw: %r",
            missing, data, raw_content,
        )
        raise ValueError(f"Faltan claves en la respuesta de IA: {missing}. Data: {data!r}")

    # --- Normalización (tolera capitalización incorrecta del modelo) --------------
    sentimiento_raw = data.get("sentimiento")
    sentimiento_str = _normalize(sentimiento_raw, _SENTIMIENTO_ALIASES, "Neutral")
    urgencia_str    = _normalize(data.get("urgencia"), _URGENCIA_ALIASES, "Media")

    try:
        sentimiento = SentimientoTipo(sentimiento_str)
    except ValueError as exc:
        logger.error(
            "Unknown sentimiento value %r (normalized from %r). Full data: %r",
            sentimiento_str, sentimiento_raw, data,
        )
        raise ValueError(
            f"Valor de sentimiento inválido: {sentimiento_raw!r}. "
            f"Se esperaba Positivo, Negativo o Neutral."
        ) from exc

    # --- Construcción del resultado -----------------------------------------------
    return ResenaIAResult(
        sentimiento=sentimiento,
        queja_principal=data.get("queja_principal"),
        resumen_ia=f"Urgencia: {urgencia_str}",
        tokens_usados=response.usage.total_tokens if response.usage else None,
        modelo_ia=response.model or settings.openrouter_model,
    )
