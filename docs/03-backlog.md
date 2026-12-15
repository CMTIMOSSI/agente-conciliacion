# 03 · Backlog

> Etapa SDLC: **planificación**. Historias por etapa, cada una con su criterio de aceptación y cómo se verifica.
> Estado: ✅ hecho y probado · 🟡 hecho, falta correr con el modelo real · ⬜ pendiente.

## Etapa 0 · Base
| # | Historia | Criterio de aceptación | Estado |
|---|---|---|---|
| 0.1 | Repo del RAG publicado con README | Público, sin secretos, README con evals | ✅ |

## Etapa 1 · Datos y conciliación determinística
| # | Historia | Criterio de aceptación | Verificación | Estado |
|---|---|---|---|---|
| 1.1 | Como analista, quiero el modelo de datos del core y del mayor | Esquema `conciliacion`; se crea con un comando | `python -m conciliacion esquema` | ✅ |
| 1.2 | Como responsable, quiero que el agente no pueda escribir en el mayor aunque el código falle | Rol de solo lectura, salvo borradores; sin acceso a las respuestas de las evals | `tests/test_guardrails.py` | ✅ |
| 1.3 | Como desarrolladora, quiero generar los 12 escenarios de forma reproducible | Misma semilla → mismos datos; cada escenario da exactamente la diferencia esperada | `tests/test_escenarios.py` | ✅ |
| 1.4 | Como analista, quiero la diferencia por cuenta (mayor − core) | E9 da cero en todas las cuentas | `tests/test_escenarios.py` | ✅ |
| 1.5 | Como analista, quiero los chequeos conocidos C1–C5 | Cada uno encuentra su causa con el monto correcto; ninguno da falso positivo en E8 | `tests/test_deterministico.py` | ✅ |
| 1.6 | Como analista, quiero un informe en modo solo workflow | Mismo formato que el del agente; lo no explicado va a residuo | `python -m conciliacion conciliar` | ✅ |

## Etapa 2 · Agente con tool use
| # | Historia | Criterio de aceptación | Verificación | Estado |
|---|---|---|---|---|
| 2.1 | Herramientas de solo lectura con parámetros (sin SQL libre) | JSON con totales; errores devueltos al modelo como texto | `tests/test_herramientas.py` | ✅ |
| 2.2 | Búsqueda en el manual (RAG) | Backend local y pgvector, elegibles por configuración | `tests/test_herramientas.py` (local) | ✅ / 🟡 pgvector |
| 2.3 | Loop agéntico escrito a mano | LLM → herramientas → LLM hasta entregar o agotar el presupuesto | `tests/test_agente.py` | ✅ |
| 2.4 | Modelo intercambiable | Ollama (por defecto) y Claude con la misma interfaz | `tests/test_llm.py` + corrida real | ✅ / 🟡 |
| 2.5 | Salida validada | Esquema, cuadre, evidencia y diferencia real; si falla, el modelo corrige | `tests/test_agente.py` | ✅ |
| 2.6 | Sin diferencia, sin agente | E9 no llama al LLM | `tests/test_agente.py` | ✅ |
| 2.7 | Robustez con modelos locales | Corrige tipos, ignora parámetros inventados, rescata llamadas escritas en texto, contexto amplio | `tests/test_herramientas.py`, `tests/test_llm.py` | ✅ |

## Etapa 3 · Evals
| # | Historia | Criterio de aceptación | Verificación | Estado |
|---|---|---|---|---|
| 3.1 | Correr los 12 escenarios en modo workflow y en modo híbrido | Tabla comparativa por modelo en `evals/` | `python -m conciliacion evals` | ✅ workflow / 🟡 híbrido |
| 3.2 | 3 corridas por escenario del agente | Aciertos sobre 3, pasos, costo y latencia | idem | 🟡 |
| 3.3 | Sin falsos culpables | E8, E9 y E10 sin causas inexistentes | idem | 🟡 |
| 3.4 | Correr solo durante horas | Una corrida rota no corta las demás; guarda el avance; muestra el tiempo restante | `tests/test_analisis.py` | ✅ |
| 3.5 | Análisis de errores automático | Cada falla clasificada en el primer punto donde se rompe | `python -m conciliacion analizar` | ✅ / 🟡 con datos reales |
| 3.6 | Chequeo previo | Base, Ollama, modelo, tool use y manual responden | `python -m conciliacion verificar` | 🟡 |

## Etapa 4 · Guardrails, aprobación humana y trazabilidad
| # | Historia | Criterio de aceptación | Verificación | Estado |
|---|---|---|---|---|
| 4.1 | Ajustes como borrador | Solo se insertan en `ajustes_propuestos`, con estado borrador | `tests/test_guardrails.py` | ✅ |
| 4.2 | Límite de pasos | Al agotarse, el agente solo puede entregar el informe | `tests/test_agente.py` | ✅ |
| 4.3 | Aprobación humana | Comando para aprobar o rechazar; nunca contabiliza | `python -m conciliacion ajustes` | ✅ |
| 4.4 | Traza de cada investigación | Cada decisión, consulta y resultado queda registrado | `trazas/` | ✅ |
| 4.6 | Presupuestos y límites de gasto | Topes por llamada, por investigación y por corrida; bucles; ajustes acotados; timeout de SQL | `tests/test_presupuesto.py` | ✅ |
| 4.7 | Verificación de evidencia contra la base | Cada referencia citada existe y respalda el tipo de causa; parametría comparada con el manual | `tests/test_verificacion.py` | ✅ |
| 4.8 | El agente solo investiga lo que SQL no explica | Sin residuo, no se llama al LLM | `tests/test_agente.py` | ✅ |
| 4.9 | Rechazos de formato que dicen qué corregir | Mensajes en español por campo | `tests/test_agente.py` | ✅ / 🟡 efecto con el modelo |
| 4.5 | Visor para la demo | HTML autocontenido, publicable en GitHub Pages, usable en el celular | `tests/test_visor.py` | ✅ |

## Próximo (después de la corrida real)
| # | Historia | Estado |
|---|---|---|
| 5.1 | Correr las evals con `qwen2.5:7b`, analizar errores e iterar (documentar cada cambio y su efecto) | ⬜ |
| 5.2 | Comparar con Claude Haiku (calidad, costo, latencia): decisión local vs nube con datos | ⬜ |
| 5.3 | Completar el caso de estudio y el README con los resultados | ⬜ |
| 5.4 | Reemplazar el manual sintético por manuales reales más largos | ⬜ |
| 5.5 | Exponer las herramientas como servidor MCP | ⬜ |
| 5.6 | Reescribir el loop con LangGraph y comparar | ⬜ |

## Deuda conocida
- El backend local del manual busca por palabras clave, no por significado.
- Los precios para el costo en USD están en la configuración: verificarlos antes de publicar resultados.
