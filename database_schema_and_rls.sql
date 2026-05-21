-- =============================================================================
-- Rikka-Inventory :: Database Schema & Row Level Security (RLS) Policies
-- Compatible con: Supabase (PostgreSQL 15+)
--
-- Este archivo es SOLO DOCUMENTACIÓN de portafolio.
-- No contiene datos reales, tokens ni credenciales.
-- Ejecutar en el SQL Editor de Supabase en el orden indicado.
-- =============================================================================


-- ─────────────────────────────────────────────────────────────────────────────
-- 0. EXTENSIONES
-- ─────────────────────────────────────────────────────────────────────────────

-- uuid_generate_v4() para PKs automáticas
create extension if not exists "uuid-ossp";


-- ─────────────────────────────────────────────────────────────────────────────
-- 1. TIPOS ENUM PERSONALIZADOS
-- ─────────────────────────────────────────────────────────────────────────────

-- Resultado del análisis de sentimiento devuelto por la IA
create type sentimiento_tipo as enum (
    'Positivo',
    'Negativo',
    'Neutral'
);

-- Canal de venta por el que se realizó una transacción
create type canal_venta as enum (
    'web',
    'marketplace',
    'b2b',
    'pos',
    'api'
);


-- ─────────────────────────────────────────────────────────────────────────────
-- 2. TABLA: productos
-- ─────────────────────────────────────────────────────────────────────────────
-- Catálogo central de productos con datos de inventario y financieros.
-- El módulo predictivo actualiza `punto_reorden` automáticamente según
-- la velocidad de ventas calculada sobre la tabla `ventas`.

create table productos (
    -- Identificadores
    id                      uuid primary key default uuid_generate_v4(),
    nombre                  varchar(255) not null,
    sku                     varchar(100) not null unique,       -- Normalizado a mayúsculas (ver Pydantic validator)
    descripcion             text,

    -- Inventario
    stock_actual            integer not null default 0 check (stock_actual >= 0),
    stock_minimo_seguridad  integer not null default 5  check (stock_minimo_seguridad >= 0),
    tiempo_entrega_dias     integer not null default 7  check (tiempo_entrega_dias > 0),
    punto_reorden           integer not null default 0  check (punto_reorden >= 0),
    -- Calculado por el módulo predictivo:
    -- punto_reorden = (velocidad_diaria_promedio * tiempo_entrega_dias) + stock_minimo_seguridad

    -- Proveedor
    proveedor_nombre        varchar(255),
    proveedor_email         varchar(255),

    -- Financiero (USD)
    precio_costo            numeric(10, 2) not null default 0.00 check (precio_costo >= 0),
    precio_venta            numeric(10, 2) not null default 0.00 check (precio_venta >= 0),

    -- Control
    activo                  boolean not null default true,
    created_at              timestamptz not null default now(),
    updated_at              timestamptz not null default now()
);

-- Índices de búsqueda frecuente
create index idx_productos_sku     on productos (sku);
create index idx_productos_activo  on productos (activo);

-- Trigger para actualizar `updated_at` automáticamente en cada UPDATE
create or replace function set_updated_at()
returns trigger language plpgsql as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

create trigger trg_productos_updated_at
    before update on productos
    for each row execute function set_updated_at();


-- ─────────────────────────────────────────────────────────────────────────────
-- 3. TABLA: ventas
-- ─────────────────────────────────────────────────────────────────────────────
-- Registro inmutable de transacciones de venta.
-- El precio unitario se almacena como dato histórico y NO se actualiza
-- si el precio del producto cambia posteriormente (trazabilidad contable).

create table ventas (
    id                uuid primary key default uuid_generate_v4(),
    producto_id       uuid not null references productos (id) on delete restrict,
    cantidad          integer not null check (cantidad > 0),
    fecha_venta       date not null default current_date,
    canal             canal_venta not null default 'web',
    precio_unitario   numeric(10, 2) not null check (precio_unitario >= 0),
    order_ref         varchar(255),           -- ID externo del pedido (Shopify, MercadoLibre, etc.)
    notas             text,
    created_at        timestamptz not null default now()

    -- Columna derivada (no almacenada):
    -- total_venta = cantidad * precio_unitario  →  calculada en capa de aplicación
);

-- Índices para el módulo predictivo (aggregations por producto y fecha)
create index idx_ventas_producto_fecha on ventas (producto_id, fecha_venta);
create index idx_ventas_fecha          on ventas (fecha_venta);


-- ─────────────────────────────────────────────────────────────────────────────
-- 4. TABLA: reseñas
-- ─────────────────────────────────────────────────────────────────────────────
-- Almacena las reseñas de clientes y los resultados del análisis de IA.
-- El flujo es: INSERT (procesado=false) → IA llama a OpenRouter →
-- UPDATE con sentimiento, queja_principal, resumen_ia (procesado=true).
-- Si la IA falla: procesado=false, error_procesamiento contiene el mensaje.

create table "reseñas" (
    id                    uuid primary key default uuid_generate_v4(),
    producto_id           uuid not null references productos (id) on delete restrict,

    -- Contenido de la reseña
    texto                 text not null,
    rating                smallint not null check (rating between 1 and 5),
    autor                 varchar(255),
    fuente                varchar(100) default 'api',   -- 'amazon', 'shopify', 'api', etc.

    -- Resultados del análisis de IA (NULL hasta que se procese)
    sentimiento           sentimiento_tipo,
    queja_principal       text,
    resumen_ia            text,

    -- Auditoría del modelo de IA
    tokens_usados         integer check (tokens_usados >= 0),
    modelo_ia             varchar(100),                 -- e.g. 'google/gemini-2.5-pro'

    -- Estado de procesamiento
    procesado             boolean not null default false,
    error_procesamiento   text,                         -- Mensaje de error si la IA falló
    procesado_at          timestamptz,                  -- NULL si aún no fue procesada

    created_at            timestamptz not null default now()
);

-- Índices para consultas de análisis y dashboards
create index idx_resenas_producto    on "reseñas" (producto_id);
create index idx_resenas_sentimiento on "reseñas" (sentimiento);
create index idx_resenas_procesado   on "reseñas" (procesado) where procesado = false;
create index idx_resenas_created     on "reseñas" (created_at desc);


-- ─────────────────────────────────────────────────────────────────────────────
-- 5. ROW LEVEL SECURITY (RLS)
-- ─────────────────────────────────────────────────────────────────────────────
--
-- Contexto de seguridad de este proyecto:
--   · El backend usa la SERVICE ROLE KEY → bypass RLS automático (acceso total).
--   · La ANON KEY nunca se expone desde el backend.
--   · RLS protege contra accesos directos no autorizados a la base de datos
--     (p.ej. si alguien obtiene la anon key o usa el cliente JS sin autenticación).
--
-- Roles relevantes en Supabase:
--   · anon          → peticiones sin autenticar (nunca deben llegar al backend)
--   · authenticated → usuario con sesión JWT válida (futuro: panel de admin)
--   · service_role  → backend API (bypass RLS — sin políticas necesarias)
-- ─────────────────────────────────────────────────────────────────────────────

-- Activar RLS en todas las tablas
alter table productos enable row level security;
alter table ventas     enable row level security;
alter table "reseñas"  enable row level security;


-- ── 5.1 Políticas para `productos` ───────────────────────────────────────────

-- Lectura pública del catálogo (solo productos activos)
-- Útil si en el futuro se expone un catálogo público sin autenticación.
create policy "productos_select_activos_publico"
    on productos for select
    to anon, authenticated
    using (activo = true);

-- Solo usuarios autenticados (admin) pueden crear, modificar o desactivar productos
create policy "productos_insert_autenticado"
    on productos for insert
    to authenticated
    with check (true);

create policy "productos_update_autenticado"
    on productos for update
    to authenticated
    using (true)
    with check (true);

-- No se permite el borrado físico — se usa borrado lógico (activo = false)
-- (No se crea política DELETE → el rol authenticated no puede borrar)


-- ── 5.2 Políticas para `ventas` ──────────────────────────────────────────────

-- Lectura de ventas solo para usuarios autenticados
create policy "ventas_select_autenticado"
    on ventas for select
    to authenticated
    using (true);

-- Inserción solo para usuarios autenticados (el backend usa service_role)
create policy "ventas_insert_autenticado"
    on ventas for insert
    to authenticated
    with check (true);

-- Las ventas son registros históricos — no se permiten updates ni deletes
-- (No se crean políticas UPDATE/DELETE)


-- ── 5.3 Políticas para `reseñas` ─────────────────────────────────────────────

-- Los usuarios anónimos NO pueden leer reseñas directamente
-- Solo usuarios autenticados pueden consultarlas (dashboard de análisis)
create policy "resenas_select_autenticado"
    on "reseñas" for select
    to authenticated
    using (true);

-- El backend (service_role) inserta y actualiza vía bypass RLS
-- Esta política permite que futuros endpoints autenticados también inserten
create policy "resenas_insert_autenticado"
    on "reseñas" for insert
    to authenticated
    with check (true);

-- No se expone update ni delete a roles no-service
-- (El procesado por IA se hace exclusivamente desde el backend con service_role)


-- ─────────────────────────────────────────────────────────────────────────────
-- 6. VISTA ÚTIL: resumen_diario_ventas
-- ─────────────────────────────────────────────────────────────────────────────
-- Agregado diario consumido por el módulo predictivo para calcular
-- la velocidad de ventas por producto (unidades/día).

create or replace view resumen_diario_ventas as
select
    producto_id,
    fecha_venta,
    sum(cantidad)                           as total_unidades,
    sum(cantidad * precio_unitario)         as total_ingresos,
    count(*)                                as num_transacciones
from ventas
group by producto_id, fecha_venta;


-- ─────────────────────────────────────────────────────────────────────────────
-- FIN DEL SCRIPT
-- =============================================================================
