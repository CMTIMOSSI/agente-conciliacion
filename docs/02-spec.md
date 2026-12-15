# Spec: Agente de investigación de diferencias de conciliación (core vs contabilidad)

> Este documento es el contrato del proyecto: define qué se construye, qué no, y cómo se verifica que funciona.

**Versión 2 (14/12/2026).** Cambios respecto de la v1:
- Se agrega el escenario **E11** (reversa contabilizada en otro período). Empezó como causa no prevista; después de 4 iteraciones sin que el agente local la encontrara, pasó a ser el chequeo **C5**. La causa no prevista ahora es **E12** (asiento por un importe distinto del de la operación). Detalle en `docs/08-iteraciones.md`.
- El agente solo se llama cuando los chequeos dejan residuo (iteración 6).
- Las evals corren **3 veces** cada escenario del agente y reportan aciertos sobre 3, porque el LLM varía entre corridas.
- El manual de imputación se escribe más largo (varias páginas, con contenido que no viene al caso), para que el RAG se justifique. Se reemplazará por manuales reales más largos cuando estén disponibles.
- Estimación revisada: unas **3 semanas** de dedicación parcial (el generador de escenarios combinados es la parte más difícil).
- `make datos` pasa a ser `python -m conciliacion datos`: `make` no viene instalado en Windows.
- Si no hay diferencia (E9), **no se llama al agente**: lo decide el código, costo cero.
- Se agrega la tabla `ajustes_propuestos` (borradores) y un rol de base de datos de solo lectura para el agente.
- El modelo es intercambiable. **Principal: Ollama local** (`qwen2.5:7b`, gratis, los datos no salen de la máquina). Comparación: Claude por API.
- La salida es un informe por cierre con una entrada por cuenta (ver `conciliacion/modelos.py`), en lugar de un JSON por cuenta.
- Se agregan trazas de cada investigación, un visor HTML para la demo, análisis de errores automático y un chequeo previo (`verificar`).

## 1. Por qué este proyecto

### 1.1 Lo que piden las búsquedas
En las búsquedas de noviembre y diciembre de 2026 para roles de EM, Tech Lead, TPM y PM de IA, los requisitos de IA que más se repiten son:

| Requisito | Dónde apareció | Estado actual |
|---|---|---|
| Adopción de IA en el SDLC (agentes de código, code review con IA, SDD) | LawnStarter, Onfleet, Nybble, Bridgenext, Pomelo | Cubierto (Ueno) |
| RAG con embeddings y base vectorial | WPP, AgileEngine, Kaizen, Talentra | Cubierto (proyecto RAG local) |
| Evaluación de modelos y análisis de errores | Talentra, dLocal | Cubierto parcialmente (evals manuales) |
| **Agentes con tool use, en producción** | Kaizen, DEUNA, Talentra, Galicia, INPULSE, **Centinel (agentes para el cierre contable)** | **Gap** |
| **Python con la API de un LLM** | WPP, DEUNA, EPAM, INPULSE | **Gap** (el RAG actual está en n8n) |
| Gobierno y guardrails de IA, de la PoC a producción | Talentra, dLocal, Galicia | Parcial |
| MCP | INPULSE, AgileEngine | Gap (opcional) |
| SQL y conciliación contra el mayor | PROVE Partners | Cubierto (experiencia real) |

### 1.2 Por qué este caso y no otro
Criterios: (1) el camino de resolución no se conoce de antemano, por lo que se justifica un agente y no un workflow; (2) el resultado es verificable, así que se puede evaluar; (3) es dominio propio y se puede defender con autoridad; (4) coincide con los avisos; (5) es acotado.

| Caso evaluado | Descartado porque |
|---|---|
| Consultas sobre normativa | Es el RAG que ya existe, no un agente |
| Auditoría de previsiones | La regla es fija: una query la resuelve mejor |
| Impacto de un cambio normativo | No tiene respuesta correcta verificable |
| Conciliación con el BCRA o corresponsales, clearing | Emparejar partidas por reglas es un workflow |
| **Core vs contabilidad de préstamos** | **Elegido:** la diferencia es un síntoma, la causa hay que investigarla y puede ser combinada |

### 1.3 Qué aporta al perfil
- Cierra los gaps de agente, tool use y Python, reutilizando el RAG existente.
- Diseño híbrido (determinístico + agente + aprobación humana): es lo que diferencia a alguien senior.
- Evals automáticas con comparación de línea base (solo workflow vs híbrido).
- Repositorio público en GitHub para mostrar en entrevistas y en el CV.

## 2. Problema

Al cierre contable, el saldo de cartera de préstamos del **core bancario** (inventario operativo) no coincide con el saldo de las cuentas contables del **mayor**. Hoy un analista investiga a mano cruzando tablas, historiales y el manual de imputación. Encontrar una causa no siempre cierra la diferencia, porque puede haber varias combinadas.

**Objetivo:** dada una diferencia por cuenta contable al cierre, explicar el 100% del monto con causas respaldadas por evidencia, o informar explícitamente el residuo no explicado. Además, proponer asientos de ajuste que una persona aprueba.

## 3. Alcance

**Incluye:**
- Préstamos y cuotas (un solo producto, una moneda: ARS).
- Un cierre (un mes de datos sintéticos).
- Las 5 causas de la sección 6.
- Propuesta de asientos de ajuste como borrador.

**No incluye:**
- Tarjetas, moneda extranjera ni tipo de cambio.
- Devengamiento de intereses.
- Conciliaciones externas (BCRA, clearing).
- Contabilizar ajustes: el agente **nunca** escribe en la contabilidad.
- Interfaz web: alcanza con una CLI y un reporte en Markdown o JSON.
- Datos reales: todo es sintético.

## 4. Arquitectura (híbrida)

```
           ┌──────────────────────────────────────────────┐
 Cierre →  │ 1. CONCILIACIÓN DETERMINÍSTICA (Python + SQL) │
           │    saldo core por cuenta vs saldo mayor       │
           │    + chequeos conocidos (C1–C5)               │
           └───────────────┬──────────────────────────────┘
                           │ diferencias + hallazgos de los chequeos
                           ▼
           ┌──────────────────────────────────────────────┐
           │ 2. AGENTE (LLM + tool use)                    │
           │    verifica, cuantifica, combina causas,      │
           │    consulta el manual (RAG), explica residuo  │
           └───────────────┬──────────────────────────────┘
                           │ informe + ajustes propuestos
                           ▼
           ┌──────────────────────────────────────────────┐
           │ 3. PERSONA: aprueba o rechaza cada ajuste     │
           └──────────────────────────────────────────────┘
```

**Principio de diseño:** lo que tiene regla fija va en SQL (más barato, preciso y auditable). El LLM investiga donde el camino depende de lo que encuentra. Nunca contabiliza.

**Reutilización del proyecto RAG:**
- Se reutiliza la instancia de Postgres con pgvector y la ingesta de n8n, para cargar el manual de imputación contable en PDF.
- Se agrega un esquema `conciliacion` en la misma base.
- El chat de n8n no se usa: el agente consulta pgvector directamente desde Python.

## 5. Modelo de datos (sintético)

| Tabla | Columnas principales |
|---|---|
| `prestamos` | id, cliente_id, producto, capital_original, fecha_alta |
| `cuotas` | id, prestamo_id, nro_cuota, vencimiento, capital, estado |
| `historial_estados` | id, entidad (prestamo/cuota), entidad_id, estado_anterior, estado_nuevo, fecha_hora |
| `operaciones_core` | id, referencia_operacion, entidad_id, tipo_evento, importe, fecha_hora |
| `parametria_contable` | producto, tipo_evento, estado, cuenta_debe, cuenta_haber |
| `asientos_mayor` | id, nro_asiento, referencia_operacion (nullable), cuenta, debe, haber, fecha_contable, origen (automatico/manual), usuario |
| `cierres` | id, fecha, hora_corte_mayor, hora_foto_core |
| `escenarios_esperados` | escenario_id, causa, cuenta, monto, referencias (para las evals; **el agente no tiene permiso para leerla**) |
| `ajustes_propuestos` | id, codigo, causa, cuenta_debe, cuenta_haber, importe, evidencia, estado (borrador/aprobado/rechazado) |
| `cuentas` | cuenta, nombre, conciliable |

**Convención de signo:** diferencia = saldo del mayor − saldo del core, por cuenta (saldo = debe − haber). El monto de cada causa es su aporte, con signo, a esa diferencia.

**Rol `agente_conciliacion`:** `SELECT` sobre todas las tablas menos `escenarios_esperados`, e `INSERT` solo sobre `ajustes_propuestos`. Así, que el agente no escriba en el mayor no depende del código: lo garantiza la base de datos.

**Documento para el RAG:** *Manual de imputación contable de préstamos* (PDF, redacción propia y sintética). Dice qué evento y qué estado van a qué cuenta. Es la fuente de verdad documentada. `parametria_contable` es lo que el sistema tiene configurado, y puede estar mal (causa 5).

## 6. Causas a detectar

| # | Causa | Firma en los datos | Cómo se investiga |
|---|---|---|---|
| 1 | Cambio de estado durante el cierre | Cambio en `historial_estados` entre `hora_corte_mayor` y `hora_foto_core`; diferencia entre cuentas (vigente/vencida) aunque el total cierre | Cruzar el historial con los horarios de cierre y consultar el manual para saber la cuenta correcta |
| 2 | Duplicado sin reversar | Dos asientos con la misma `referencia_operacion` y ninguna reversa | Distinguirlo de un **duplicado legítimo** (dos cuotas de igual importe con referencias distintas) |
| 3 | Operación no contabilizada | Está en `operaciones_core` y no tiene asiento con esa referencia | Verificar el evento y la cuenta que debería haber afectado |
| 4 | Asiento manual sin correlato | `origen = manual`, sin referencia o con una referencia inexistente en el core | Informar usuario, fecha e importe; no se presume error, se marca para revisión |
| 5 | Parametría contable incorrecta | Las operaciones de un evento van a una cuenta distinta de la que indica el manual | **Requiere RAG:** comparar `parametria_contable` con el manual |
| — | **Otra (no prevista)** | Cualquier causa fuera de las 5. Se informa como `otra` con descripción | Sin chequeo ni pista en el prompt: el agente tiene que investigarla. Se prueba con E12 |

## 7. Herramientas del agente

Todas son de solo lectura, con parámetros. **No hay SQL libre:** es más seguro y auditable.

| Herramienta | Entrada | Salida |
|---|---|---|
| `obtener_diferencias(cierre_id)` | cierre | diferencias por cuenta + hallazgos de C1–C5 |
| `buscar_asientos(cuenta, desde, hasta, referencia?, origen?)` | filtros | asientos del mayor |
| `buscar_operaciones_core(entidad_id?, referencia?, desde, hasta)` | filtros | operaciones del core |
| `historial_estados(entidad_id?, desde, hasta)` | filtros | cambios de estado con hora |
| `obtener_parametria(producto, tipo_evento)` | filtros | cuentas configuradas |
| `buscar_manual(pregunta)` | texto | fragmentos del manual con página (pgvector) |
| `proponer_ajuste(causa, cuenta_debe, cuenta_haber, importe, evidencia)` | datos del ajuste | borrador guardado; **no contabiliza** |

## 8. Reglas de comportamiento del agente

- Toda causa informada cita evidencia: ids de asientos y operaciones, y página del manual cuando aplica.
- La suma de los montos explicados más el residuo es igual a la diferencia. Si no puede explicar algo, lo informa como **residuo no explicado**; no inventa causas.
- Si no hay diferencia, responde que no hay nada que investigar y no llama herramientas innecesarias.
- Límite de 15 llamadas a herramientas por diferencia. Si lo alcanza, informa lo encontrado y el residuo.
- Los ajustes quedan siempre como borrador para aprobación humana.

**Salida (JSON validado con Pydantic):**
```json
{
  "cierre_id": 1,
  "cuenta": "1311 - Préstamos vigentes",
  "diferencia": 100000,
  "causas": [
    {"tipo": "duplicado_sin_reversar", "monto": 60000, "evidencia": ["asiento 881", "asiento 882", "ref OP-5521"]},
    {"tipo": "cambio_estado_cierre", "monto": 40000, "evidencia": ["cuota 3312 vigente→vencida 23:47", "manual p. 4"]}
  ],
  "residuo_no_explicado": 0,
  "ajustes_propuestos": ["AJ-001", "AJ-002"],
  "pasos": 7,
  "costo_usd": 0.03,
  "latencia_s": 18
}
```

## 9. Modelo de lenguaje

- **Principal (v2):** Ollama local con un modelo con tool use (`qwen2.5:7b`). Gratis y los datos no salen de la máquina.
- *(v1 decía: API de Claude con tool use. Queda como comparación.)*
- **Comparación:** Claude Haiku por API. El modelo de 3B del proyecto RAG no es confiable eligiendo herramientas.
- **Decisión documentada en el README:** cuándo conviene local (datos confidenciales, costo fijo) y cuándo nube (calidad de razonamiento y de selección de herramientas).

## 10. Evaluación

**Escenarios (10).** Cada uno se genera con un script reproducible y tiene su respuesta esperada en `escenarios_esperados`.

| # | Escenario |
|---|---|
| E1–E5 | Una causa por escenario (causas 1 a 5) |
| E6 | Causas combinadas: duplicado + cambio de estado |
| E7 | Causas combinadas: no contabilizada + parametría incorrecta |
| E8 | Duplicado **legítimo** (no se debe proponer ajuste) |
| E9 | Sin diferencia |
| E10 | Residuo inexplicable con las herramientas disponibles (se debe informar como no explicado) |
| E11 | Reversa de un cobro registrada en noviembre y contabilizada con fecha de diciembre. La detecta C5 (desde la iteración 5) |
| E12 | **Causa no prevista:** cobro de 25.000 contabilizado por 22.500. No la detecta ningún chequeo |

**Métricas:**

| Métrica | Definición |
|---|---|
| Causa correcta | Tipo de causa igual al esperado (por causa) |
| Monto explicado | Error absoluto del monto por causa |
| Sin falsos culpables | E8, E9 y E10 no reportan causas inexistentes |
| Pasos | Llamadas a herramientas por escenario |
| Costo y latencia | USD y segundos por escenario |

**Línea base:** correr los mismos escenarios en modo **solo workflow** (chequeos C1–C5, sin agente) y en modo **híbrido**. La diferencia muestra dónde el agente agrega valor (E5, E7, E12) y dónde no hace falta.

**Ejecución:** con `pytest` o un script `run_evals.py` que se corre ante cada cambio. Los resultados se guardan en `evals/resultados.md`.

**Repeticiones:** cada escenario del agente se corre 3 veces (configurable). Se reporta aciertos sobre 3: un escenario que da bien 2 de 3 no es confiable aunque "pase".

**Límite declarado:** 12 escenarios sirven para encontrar patrones de falla, no para afirmar un porcentaje de precisión.

## 11. Criterios de aceptación

- [ ] `python -m conciliacion datos` genera los 12 escenarios de forma reproducible (con semilla fija).
- [ ] La conciliación determinística detecta todas las diferencias y los hallazgos de C1–C5.
- [ ] El agente explica correctamente la causa y el monto en al menos 9 de 12 escenarios, en 3 de 3 corridas.
- [ ] El agente resuelve E5, E7 o E12 (donde el workflow solo falla); si no, el agente no se justifica y el README lo dice.
- [ ] E8, E9 y E10 no tienen falsos culpables.
- [ ] Ningún camino del código escribe en `asientos_mayor`.
- [ ] `run_evals.py` imprime la tabla comparativa entre solo workflow e híbrido, con costo y latencia.
- [ ] El README explica el problema, la arquitectura, las decisiones, los resultados y las limitaciones (mismo formato que el proyecto RAG).

## 12. Etapas

La estimación es orientativa y supone dedicación parcial.

| Etapa | Entregable | Lo que se aprende | Estimación |
|---|---|---|---|
| 0 | Repo en GitHub; README del RAG actual con dominio explícito | — | 1 día |
| 1 | Modelo de datos, generador de escenarios, conciliación determinística y chequeos C1–C5 | (Fortaleza propia: SQL) | 2–3 días |
| 2 | Agente con tool use: loop, 6 herramientas de lectura, salida validada | **Tool use, loop agéntico, Python + API** | 3–4 días |
| 3 | `run_evals.py` + comparación workflow vs híbrido + costo y latencia | **Evals automáticas** | 2 días |
| 4 | `proponer_ajuste`, guardrails (límite de pasos, solo lectura), README final | **Guardrails, human-in-the-loop** | 1–2 días |
| 5 (opcional) | Herramientas expuestas como servidor MCP, usables desde Claude Desktop o Claude Code | **MCP** | 1–2 días |

**Si hay que cortar:** cortar en la etapa 3, nunca antes. Las etapas 2 y 3 son las que cierran los gaps.

## 13. Stack

- Python 3.10+, Ollama (o SDK de Anthropic), Pydantic (salida estructurada), psycopg (Postgres).
- Postgres + pgvector (instancia existente) y la ingesta en n8n para el manual.
- pytest para las evals.
- Sin framework de agentes en la primera versión: el loop se escribe a mano para entenderlo. LangGraph queda como mejora posterior, si un aviso lo pide.

## 14. Riesgos

| Riesgo | Mitigación |
|---|---|
| Datos sintéticos poco realistas | Inyectar los tipos de error vistos en cierres reales, sin datos reales |
| El agente "encuentra" causas que no existen | Escenarios E8–E10 y la regla de residuo no explicado |
| Costo de API en las evals | 10 escenarios, modelo chico para iterar y modelo grande para la corrida final |
| Alcance que crece | Sección 3 (No incluye) como contrato |

## 15. Preguntas de entrevista que este proyecto permite responder

- ¿Cuál es la diferencia entre un workflow y un agente, y cuándo usar cada uno?
- ¿Cómo evitás que un agente invente o actúe de más? (Solo lectura, sin SQL libre, límite de pasos, residuo explícito, aprobación humana.)
- ¿Cómo sabés que un agente funciona antes de ponerlo en producción? (Evals con respuesta conocida, línea base, casos negativos.)
- ¿Cuánto cuesta y cuánto tarda? (Costo y latencia medidos por escenario.)
- ¿Local o nube? (Decisión documentada con su trade-off.)
- ¿Cómo combinás RAG con datos estructurados? (Causa 5: parametría vs manual.)
