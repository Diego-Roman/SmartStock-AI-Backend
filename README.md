# 🧠 SmartStock-AI-Backend

> API REST B2B que fusiona **gestión de inventario inteligente** con un **motor de análisis de reseñas impulsado por IA** — todo en un backend listo para producción.

Cada reseña que entra a la API es procesada por un LLM que clasifica el sentimiento, identifica la queja principal y asigna un nivel de urgencia. Los resultados se persisten en **Supabase (PostgreSQL)** con políticas de seguridad RLS. El modelo de IA se intercambia con una sola variable de entorno, sin tocar el código.

---

## ✨ Características principales

- 🤖 **Análisis de reseñas con IA** — Sentimiento (Positivo / Negativo / Neutral), queja principal y urgencia (Alta / Media / Baja) extraídos automáticamente de cada reseña.
- 🔄 **Arquitectura modelo-agnóstica** — Gemini 2.5 Pro, Claude Sonnet, GPT-4o o cualquier modelo de OpenRouter, intercambiables al vuelo con una variable de entorno.
- 🛡️ **Resiliencia en el pipeline** — Un fallo del LLM nunca bloquea la escritura: la reseña se guarda con `procesado=false` y el error registrado, lista para reprocesar.
- 📊 **Auditoría de costos** — Cada llamada registra tokens consumidos y modelo utilizado, habilitando alertas de presupuesto y análisis de drift.
- 📦 **Gestión de inventario B2B** — Catálogo de productos, seguimiento de stock, puntos de reorden automáticos y trazabilidad de ventas por canal.
- 🔒 **Seguridad por diseño** — Cero credenciales en el código. Base de datos protegida con políticas **RLS (Row Level Security)** documentadas en `database_schema_and_rls.sql`.

---

## 🏗️ Stack tecnológico

| Capa | Tecnología |
|---|---|
| 🚀 Framework web | FastAPI 0.111 + Uvicorn |
| ✅ Validación de datos | Pydantic v2 |
| 🗄️ Base de datos | Supabase (PostgreSQL 15+) |
| 🤖 Integración LLM | OpenRouter via SDK compatible con OpenAI |
| 🧠 Modelos soportados | Gemini 2.5 Pro, Claude Sonnet, GPT-4o y más |
| 🐍 Lenguaje | Python 3.12 |

---

## 📁 Estructura del proyecto

```
app/
├── main.py              # Punto de entrada ASGI; routers y middleware
├── config.py            # Settings tipados con pydantic-settings (carga .env)
├── database.py          # Fábrica del cliente Supabase (singleton cacheado)
├── models/
│   ├── producto.py      # Esquemas Pydantic — dominio Productos
│   ├── venta.py         # Esquemas Pydantic — dominio Ventas
│   └── resena.py        # Esquemas Pydantic — dominio Reseñas + enums de IA
├── routers/
│   └── resenas.py       # Endpoints de análisis y persistencia de reseñas
├── services/
│   └── ai_service.py    # Integración OpenRouter; parseo robusto de JSON del LLM
└── utils/               # Reservado para helpers transversales

database_schema_and_rls.sql   # DDL completo + políticas RLS para Supabase
.env.example                  # Plantilla de variables de entorno (sin credenciales)
requirements.txt              # Dependencias del proyecto
```

---

## 🔄 Arquitectura modelo-agnóstica con OpenRouter

Una de las decisiones de diseño más importantes del proyecto es el **desacoplamiento total entre el código y el proveedor de IA**. La capa de servicio se comunica con OpenRouter usando el SDK estándar de OpenAI con `base_url` sobreescrito. Cambiar de modelo es tan simple como editar una línea en `.env`:

```env
# 🟢 Gemini 2.5 Pro — alto rendimiento, costo optimizado
OPENROUTER_MODEL="google/gemini-2.5-pro"

# 🔵 Claude 3.5 Sonnet — precisión máxima en análisis de texto
OPENROUTER_MODEL="anthropic/claude-3.5-sonnet"

# 🟡 GPT-4o — equilibrio entre costo y capacidad
OPENROUTER_MODEL="openai/gpt-4o"
```

> **¿Por qué importa esto en B2B?** Los requisitos de costo, latencia y precisión varían según el volumen de reseñas y las políticas de cada cliente. Esta arquitectura permite adaptarse a esas necesidades sin ciclos de desarrollo adicionales.

---

## 🔒 Base de datos y seguridad

| Mecanismo | Detalle |
|---|---|
| 🗄️ Motor | Supabase — PostgreSQL 15+ gestionado |
| 🔑 Autenticación | `service_role` key exclusivamente en el backend; nunca expuesta al frontend |
| 🛡️ RLS | Habilitado en `productos`, `ventas` y `reseñas`; políticas por rol documentadas |
| 📄 DDL completo | `database_schema_and_rls.sql` — tablas, índices, triggers, ENUMs y políticas |

El archivo `database_schema_and_rls.sql` en la raíz del repositorio está listo para ejecutarse directamente en el SQL Editor de Supabase.

---

## 🌐 Endpoints disponibles

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/` | Health check — nombre, versión y estado del servicio |
| `POST` | `/api/v1/resenas/analizar` | Analiza una reseña con IA y la persiste |
| `GET` | `/docs` | 📖 Documentación interactiva Swagger UI |
| `GET` | `/redoc` | 📘 Documentación alternativa ReDoc |

---

## ⚡ Instalación y puesta en marcha

### Requisitos previos

- 🐍 Python 3.12 o superior
- 🗄️ Proyecto activo en [Supabase](https://supabase.com) con el schema de `database_schema_and_rls.sql` ejecutado
- 🤖 API key de [OpenRouter](https://openrouter.ai)

### Pasos

**1️⃣ Clonar el repositorio**

```bash
git clone https://github.com/tu-usuario/SmartStock-AI-Backend.git
cd SmartStock-AI-Backend
```

**2️⃣ Crear y activar el entorno virtual**

```bash
# Crear el entorno
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

**3️⃣ Instalar dependencias**

```bash
pip install -r requirements.txt
```

**4️⃣ Configurar variables de entorno**

```bash
cp .env.example .env
# Editar .env con tus credenciales reales
```

**5️⃣ Levantar el servidor**

```bash
uvicorn app.main:app --reload
```

📖 Swagger UI disponible en: `http://127.0.0.1:8000/docs`

---

## ⚙️ Variables de entorno

Ver `.env.example` para la lista completa y comentada. Las variables obligatorias son:

| Variable | Descripción |
|---|---|
| `SUPABASE_URL` | URL del proyecto (Supabase > Settings > API > Project URL) |
| `SUPABASE_SERVICE_ROLE_KEY` | JWT de service_role (Settings > API > Project API Keys) |
| `OPENROUTER_API_KEY` | API key de OpenRouter |
| `OPENROUTER_MODEL` | Identificador del modelo LLM activo |

> ⚠️ **Nunca subas el archivo `.env` a un repositorio público.** Está bloqueado en `.gitignore`. Usa siempre `.env.example` como referencia.

---

## 📄 Licencia

MIT
