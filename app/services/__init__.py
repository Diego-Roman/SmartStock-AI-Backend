"""
Integraciones con servicios externos y lógica de negocio.

Los módulos aquí son callables sin estado invocados por los routers.
El orden de capas es estricto: routers importan de services, services
importan de models. Los services no deben importar de ``app.routers``.
"""
