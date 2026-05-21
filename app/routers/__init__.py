"""
Paquete de routers HTTP.

Cada submódulo expone una instancia ``APIRouter`` que se registra en la
aplicación FastAPI dentro de ``app.main``. Los routers no deben importarse
entre sí; las lecturas entre dominios pasan por la capa de servicios o
llamadas directas a la base de datos.
"""
