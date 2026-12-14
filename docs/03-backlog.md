# 03 · Backlog

> Etapa SDLC: **planificación**. Historias por etapa, cada una con su criterio de aceptación y cómo se verifica.
> Estado: ✅ hecho y probado · 🟡 hecho, falta probar con el modelo real · ⬜ pendiente.

## Etapa 0 · Base
| # | Historia | Criterio de aceptación | Estado |
|---|---|---|---|
| 0.1 | Repo del RAG publicado con README | Público, sin secretos, README con evals | ✅ |

## Etapa 1 · Datos y conciliación determinística
| # | Historia | Criterio de aceptación | Verificación | Estado |
|---|---|---|---|---|
| 1.1 | Como analista, quiero el modelo de datos del core y del mayor | Esquema `conciliacion` con 10 tablas; se crea con un comando | `python -m conciliacion esquema` | ✅ |
| 1.2 | Como desarrolladora, quiero que el agente no pueda escribir en el mayor aunque el código falle | Rol `agente_conciliacion`: solo lectura, salvo `ajustes_propuestos`; sin acceso a `escenarios_esperados` | `tests/test_guardrails.py` | ✅ |
| 1.3 | Como desarrolladora, quiero generar los 11 escenarios de forma reproducible | Misma semilla → mismos datos; cada escenario genera exactamente la diferencia esperada | `tests/test_escenarios.py` | ✅ |
| 1.4 | Como analista, quiero la diferencia por cuenta (mayor − core) | Sin causas inyectadas (E9), la diferencia es cero en todas las cuentas | `tests/test_escenarios.py` | ✅ |
| 1.5 | Como analista, quiero los chequeos conocidos C1–C4 | Cada chequeo encuentra su causa con el monto correcto, y no da falsos positivos en E8 | `tests/test_deterministico.py` | ✅ |
| 1.6 | Como analista, quiero un informe en modo "solo workflow" | Mismo formato que el del agente; lo no explicado va a residuo | `python -m conciliacion conciliar` | ✅ |

## Etapa 2 · Agente con tool use
| # | Historia | Criterio de aceptación | Verificación | Estado |
|---|---|---|---|---|
| 2.1 | Herramientas de solo lectura con parámetros (sin SQL libre) | 6 herramientas; cada una devuelve JSON; errores devueltos al modelo, no excepciones | `tests/test_herramientas.py` | ✅ |
| 2.2 | Búsqueda en el manual (RAG) | Backend local (palabras clave) y backend pgvector (el del proyecto RAG), elegibles por configuración | `tests/test_herramientas.py` (local) | ✅ / 🟡 pgvector |
| 2.3 | Loop agéntico escrito a mano | LLM → herramientas → LLM hasta entregar el informe o llegar al límite | `tests/test_agente.py` con LLM falso | ✅ |
| 2.4 | Modelo intercambiable | Claude (API) y Ollama con la misma interfaz | Corrida real | 🟡 |
| 2.5 | Salida validada | Pydantic + reglas de negocio: cuadre, evidencia, cuentas correctas; si falla, el modelo corrige | `tests/test_agente.py` | ✅ |
| 2.6 | Sin diferencia, sin agente | E9 no llama al LLM | `tests/test_agente.py` | ✅ |

## Etapa 3 · Evals
| # | Historia | Criterio de aceptación | Verificación | Estado |
|---|---|---|---|---|
| 3.1 | Correr los 11 escenarios en modo workflow y en modo híbrido | Tabla comparativa en `evals/resultados.md` | `python -m conciliacion evals` | ✅ workflow / 🟡 híbrido |
| 3.2 | 3 corridas por escenario del agente | Aciertos sobre 3, pasos, costo y latencia promedio | idem | 🟡 |
| 3.3 | Sin falsos culpables | E8, E9, E10 sin causas inexistentes | idem | 🟡 |

## Etapa 4 · Guardrails y aprobación humana
| # | Historia | Criterio de aceptación | Verificación | Estado |
|---|---|---|---|---|
| 4.1 | Ajustes como borrador | `proponer_ajuste` solo inserta en `ajustes_propuestos` con estado borrador | `tests/test_guardrails.py` | ✅ |
| 4.2 | Límite de pasos | Al llegar al límite, el agente solo puede entregar el informe; lo no explicado va a residuo | `tests/test_agente.py` | ✅ |
| 4.3 | Aprobación humana | Comando para aprobar o rechazar cada borrador; nunca contabiliza | `python -m conciliacion ajustes` | ✅ |

## Etapa 5 · Opcional
| # | Historia | Estado |
|---|---|---|
| 5.1 | Exponer las herramientas como servidor MCP | ⬜ |
| 5.2 | Reescribir el loop con LangGraph y comparar | ⬜ |
| 5.3 | Reemplazar el manual sintético por manuales reales más largos | ⬜ |

## Deuda conocida
- El backend local del manual busca por palabras clave, no por significado. Sirve para probar; el de verdad es pgvector.
- El costo en USD usa precios cargados en la configuración: verificarlos antes de publicar resultados.
