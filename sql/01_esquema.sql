-- Esquema de la conciliación core vs mayor (datos sintéticos).
-- Se ejecuta con: python -m conciliacion esquema

DROP SCHEMA IF EXISTS conciliacion CASCADE;
CREATE SCHEMA conciliacion;
SET search_path TO conciliacion;

-- Plan de cuentas
CREATE TABLE cuentas (
    cuenta      TEXT PRIMARY KEY,
    nombre      TEXT NOT NULL,
    conciliable BOOLEAN NOT NULL
);

-- Core: préstamos y cuotas
CREATE TABLE prestamos (
    id               INTEGER PRIMARY KEY,
    cliente_id       INTEGER NOT NULL,
    producto         TEXT NOT NULL,
    capital_original NUMERIC(14,2) NOT NULL,
    fecha_alta       DATE NOT NULL
);

CREATE TABLE cuotas (
    id          INTEGER PRIMARY KEY,
    prestamo_id INTEGER NOT NULL REFERENCES prestamos(id),
    nro_cuota   INTEGER NOT NULL,
    vencimiento DATE NOT NULL,
    capital     NUMERIC(14,2) NOT NULL,
    estado      TEXT NOT NULL CHECK (estado IN ('vigente','vencida','cancelada'))
);

CREATE TABLE historial_estados (
    id              SERIAL PRIMARY KEY,
    entidad         TEXT NOT NULL CHECK (entidad IN ('prestamo','cuota')),
    entidad_id      INTEGER NOT NULL,
    estado_anterior TEXT,
    estado_nuevo    TEXT NOT NULL,
    fecha_hora      TIMESTAMP NOT NULL
);

CREATE TABLE operaciones_core (
    id                   SERIAL PRIMARY KEY,
    referencia_operacion TEXT NOT NULL UNIQUE,
    entidad              TEXT NOT NULL CHECK (entidad IN ('prestamo','cuota')),
    entidad_id           INTEGER NOT NULL,
    tipo_evento          TEXT NOT NULL,
    importe              NUMERIC(14,2) NOT NULL,
    fecha_hora           TIMESTAMP NOT NULL
);

-- Configuración contable del sistema (puede estar mal: causa 5)
CREATE TABLE parametria_contable (
    producto     TEXT NOT NULL,
    tipo_evento  TEXT NOT NULL,
    estado       TEXT NOT NULL,
    cuenta_debe  TEXT NOT NULL REFERENCES cuentas(cuenta),
    cuenta_haber TEXT NOT NULL REFERENCES cuentas(cuenta),
    PRIMARY KEY (producto, tipo_evento, estado)
);

-- Mayor: una fila por línea de asiento
CREATE TABLE asientos_mayor (
    id                   SERIAL PRIMARY KEY,
    nro_asiento          INTEGER NOT NULL,
    referencia_operacion TEXT,
    cuenta               TEXT NOT NULL REFERENCES cuentas(cuenta),
    debe                 NUMERIC(14,2) NOT NULL DEFAULT 0,
    haber                NUMERIC(14,2) NOT NULL DEFAULT 0,
    fecha_contable       DATE NOT NULL,
    origen               TEXT NOT NULL CHECK (origen IN ('automatico','manual','reversa')),
    usuario              TEXT NOT NULL
);

CREATE TABLE cierres (
    id               INTEGER PRIMARY KEY,
    fecha            DATE NOT NULL,
    hora_corte_mayor TIMESTAMP NOT NULL,
    hora_foto_core   TIMESTAMP NOT NULL
);

-- Respuestas esperadas de las evals. El agente NO tiene permiso para leerla.
CREATE TABLE escenarios_esperados (
    escenario_id TEXT NOT NULL,
    causa        TEXT NOT NULL,
    cuenta       TEXT NOT NULL,
    monto        NUMERIC(14,2) NOT NULL,
    referencias  TEXT
);

-- Borradores de ajuste: lo único que el agente puede escribir.
CREATE TABLE ajustes_propuestos (
    id           SERIAL PRIMARY KEY,
    codigo       TEXT NOT NULL UNIQUE,
    cierre_id    INTEGER NOT NULL,
    causa        TEXT NOT NULL,
    cuenta_debe  TEXT NOT NULL REFERENCES cuentas(cuenta),
    cuenta_haber TEXT NOT NULL REFERENCES cuentas(cuenta),
    importe      NUMERIC(14,2) NOT NULL CHECK (importe > 0),
    evidencia    TEXT NOT NULL CHECK (length(evidencia) >= 10),
    estado       TEXT NOT NULL DEFAULT 'borrador' CHECK (estado IN ('borrador','aprobado','rechazado')),
    creado_en    TIMESTAMP NOT NULL DEFAULT now(),
    resuelto_por TEXT,
    resuelto_en  TIMESTAMP,
    CHECK (cuenta_debe <> cuenta_haber)
);

-- Qué escenario está cargado
CREATE TABLE meta (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);

CREATE INDEX ix_asientos_ref    ON asientos_mayor (referencia_operacion);
CREATE INDEX ix_asientos_cuenta ON asientos_mayor (cuenta, fecha_contable);
CREATE INDEX ix_ops_fecha       ON operaciones_core (fecha_hora);
CREATE INDEX ix_hist_fecha      ON historial_estados (fecha_hora);
