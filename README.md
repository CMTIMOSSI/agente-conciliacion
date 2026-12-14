# Agente de conciliación: core vs contabilidad

Agente que investiga **por qué no cierra** la conciliación entre la cartera de préstamos del core bancario y el mayor contable: encuentra las causas, cuantifica cada una con evidencia, informa lo que no puede explicar y propone asientos de ajuste **como borrador** para aprobación humana. Nunca contabiliza.

Diseño **híbrido**: lo que tiene regla fija se resuelve en SQL; el LLM solo investiga donde el camino depende de lo que encuentra. Y se mide con evals contra la línea base sin agente.

> Datos 100% sintéticos y reproducibles. El manual contable es de redacción propia.

## Problema

Al cierre, el saldo de cartera del core no coincide con el mayor. Un analista investiga a mano cruzando tablas, historiales y el manual de imputación. Muchas veces hay **varias causas combinadas**, y encontrar una no cierra la diferencia.

Detalle en [docs/01-definicion.md](docs/01-definicion.md).

## Arquitectura

```
           ┌───────────────────────────────────────────────┐
 Cierre →  │ 1. DETERMINÍSTICA (SQL)                        │
           │    diferencia por cuenta + chequeos C1–C4      │──► sin diferencia: fin (costo 0)
           └───────────────┬───────────────────────────────┘
                           ▼
           ┌───────────────────────────────────────────────┐
           │ 2. AGENTE (LLM + tool use, loop a mano)        │
           │    6 herramientas de solo lectura + manual RAG │
           │    salida validada (Pydantic + cuadre)         │
           └───────────────┬───────────────────────────────┘
                           ▼
           ┌───────────────────────────────────────────────┐
           │ 3. PERSONA: aprueba o rechaza cada ajuste      │
           └───────────────────────────────────────────────┘
```

Cómo funciona el loop, pieza por pieza: [docs/04-como-funciona-el-agente.md](docs/04-como-funciona-el-agente.md).

## Decisiones de diseño

| Decisión | Por qué |
|---|---|
| SQL primero, agente después | Lo que tiene regla fija es más barato, exacto y auditable en SQL. El agente no reemplaza chequeos: investiga lo que ellos no cubren. |
| Sin diferencia, no se llama al LLM | Lo decide el código: costo cero en el caso más común. |
| Herramientas con parámetros, sin SQL libre | El modelo elige filtros, no escribe consultas. Más seguro y auditable. |
| Solo lectura garantizada por Postgres | El rol del agente no puede escribir en el mayor ni leer las respuestas de las evals. No depende del prompt. |
| Totales calculados en las herramientas | Los LLM suman mal: la aritmética la hace SQL. |
| Validación en código del informe | Cuadre por cuenta, evidencia obligatoria y diferencia real. Si falla, el modelo corrige. |
| Residuo no explicado como salida válida | Mejor "no sé" que una causa inventada. Se mide con E8–E10. |
| Loop escrito a mano, sin framework | Para entender lo que un framework hace por debajo. LangGraph queda como comparación. |
| Modelo intercambiable (Claude u Ollama) | La decisión local vs nube queda como configuración y se mide con las evals. |

## Escenarios y evaluación

11 escenarios con respuesta conocida, generados con semilla fija:

| # | Escenario | ¿Lo resuelve el workflow solo? |
|---|---|---|
| E1–E4 | Una causa conocida cada uno | Sí |
| E5 | Parametría contable incorrecta (requiere el manual) | **No** |
| E6 | Duplicado + cambio de estado | Sí |
| E7 | No contabilizada + parametría incorrecta | **No** |
| E8 | Duplicado legítimo (trampa) + no contabilizada | Sí |
| E9 | Sin diferencia | Sí |
| E10 | Residuo inexplicable | Sí (lo deja como residuo) |
| E11 | **Causa no prevista:** reversa contabilizada en otro período | **No** |

**Línea base medida (solo workflow): 8 de 11.** El agente se justifica solo si resuelve E5, E7 o E11 sin romper los demás. Los resultados del modo híbrido se publican en [evals/resultados.md](evals/resultados.md).

Criterio de acierto, estricto: cada causa con el tipo, la cuenta y el monto correctos, sin causas de más, y con el residuo esperado. El agente corre 3 veces por escenario y se reporta aciertos sobre 3.

**Límite declarado:** 11 escenarios sirven para encontrar patrones de falla, no para afirmar un porcentaje de precisión.

## Cómo correrlo (Windows, PowerShell)

Requisitos: Python 3.10+, el Postgres del proyecto RAG levantado con Docker. Para el modo híbrido, una API key de Claude u Ollama con un modelo con tool use (`qwen2.5:7b` o mayor).

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # y completar

python -m conciliacion esquema          # crea el esquema y el rol del agente
python -m conciliacion datos            # genera y verifica los 11 escenarios
python -m pytest -q                     # 51 tests

python -m conciliacion cargar E7
python -m conciliacion conciliar        # informe solo workflow
python -m conciliacion investigar -v    # informe del agente, mostrando cada paso
python -m conciliacion ajustes          # borradores; --aprobar AJ-1-001

python -m conciliacion evals --escenarios E5 E7 E11 --repeticiones 1   # prueba barata
python -m conciliacion evals                                            # completas
```

Para usar el manual por pgvector: subir `docs/manual/Manual_imputacion_prestamos.pdf` a la carpeta de Drive del proyecto RAG, correr la ingesta de n8n y poner `MANUAL_BACKEND=pgvector`.

## Estructura

```
conciliacion/
  escenarios.py       generador reproducible de los 11 escenarios
  deterministico.py   diferencias + chequeos C1–C4 + modo solo workflow
  herramientas.py     herramientas del agente (solo lectura)
  manual.py           búsqueda en el manual: local o pgvector
  prompts.py          instrucciones del agente
  agente.py           el loop
  llm.py              Claude / Ollama con una misma interfaz
  evals.py            evaluación workflow vs híbrido
sql/                  esquema y rol de solo lectura
docs/                 definición, spec, backlog, guía del agente, manual
tests/                51 tests (mecánica y guardrails, con LLM falso)
```

## Limitaciones conocidas

- Datos sintéticos: un solo producto, una moneda, sin intereses.
- El backend local del manual busca por palabras clave, no por significado.
- Los tests prueban la mecánica con un LLM falso; la calidad del razonamiento solo la miden las evals con el modelo real.
- El chequeo C3 verifica que el asiento exista, no que su fecha contable sea la correcta. Es deliberado: deja el hueco que prueba E11.

## Próximos pasos

- Correr las evals con Claude (Haiku y Sonnet) y con Ollama, y comparar calidad, costo y latencia.
- Reemplazar el manual sintético por manuales reales más largos.
- Exponer las herramientas como servidor MCP.
- Reescribir el loop con LangGraph y comparar.
