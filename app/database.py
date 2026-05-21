"""
Fábrica del cliente Supabase y dependencia de FastAPI.

El cliente se inicializa con la clave service_role, que bypasea RLS y
otorga acceso completo a la base de datos. Esta clave nunca debe exponerse
al frontend ni incluirse en bundles del lado del cliente.

Uso en un router::

    from app.database import get_supabase
    from supabase import Client
    from fastapi import Depends

    @router.get("/ejemplo")
    async def ejemplo(db: Client = Depends(get_supabase)):
        return db.table("productos").select("*").execute()
"""

from functools import lru_cache

from supabase import Client, create_client

from app.config import settings


@lru_cache
def get_supabase() -> Client:
    """Retorna un cliente Supabase cacheado y autenticado.

    ``@lru_cache`` garantiza que se reutilice una única instancia ``Client``
    en todas las peticiones, evitando el overhead del handshake TLS y la
    validación del token por cada request. La clave service_role se lee
    desde ``settings`` en la primera llamada; las llamadas siguientes
    retornan el objeto cacheado sin tocar el entorno ni el disco.

    Retorna:
        Client: Cliente Supabase autenticado con la clave service_role.
            Bypasea RLS; cada consulta ejecutada con él corre con privilegios
            equivalentes a superusuario, acotados al proyecto.

    Lanza:
        Exception: Propaga cualquier error de conexión lanzado por el SDK de
            Supabase durante la inicialización del cliente (ej. URL o clave
            con formato inválido).
    """
    return create_client(
        supabase_url=settings.supabase_url,
        supabase_key=settings.supabase_service_role_key,
    )


# Singleton a nivel de módulo — disponible para importaciones directas donde DI no aplica
supabase_client: Client = get_supabase()
