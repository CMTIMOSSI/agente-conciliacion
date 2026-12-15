-- Rol de base de datos del agente.
-- Guardrail: que el agente no escriba en el mayor no depende del código, lo garantiza Postgres.
-- La contraseña la pasa el comando "esquema" desde AGENTE_DB_PASSWORD (.env).

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agente_conciliacion') THEN
        CREATE ROLE agente_conciliacion LOGIN;
    END IF;
END $$;

GRANT USAGE ON SCHEMA conciliacion TO agente_conciliacion;

-- Ninguna consulta del agente puede colgar la base: tope de 10 segundos y de conexiones
ALTER ROLE agente_conciliacion SET statement_timeout = '10s';
ALTER ROLE agente_conciliacion CONNECTION LIMIT 5;

-- Lectura de todo lo operativo
GRANT SELECT ON
    conciliacion.cuentas,
    conciliacion.prestamos,
    conciliacion.cuotas,
    conciliacion.historial_estados,
    conciliacion.operaciones_core,
    conciliacion.parametria_contable,
    conciliacion.asientos_mayor,
    conciliacion.cierres,
    conciliacion.ajustes_propuestos,
    conciliacion.meta
TO agente_conciliacion;

-- Única escritura permitida: borradores de ajuste
GRANT INSERT ON conciliacion.ajustes_propuestos TO agente_conciliacion;
GRANT USAGE ON SEQUENCE conciliacion.ajustes_propuestos_id_seq TO agente_conciliacion;

-- Sin acceso a las respuestas de las evals
REVOKE ALL ON conciliacion.escenarios_esperados FROM agente_conciliacion;
