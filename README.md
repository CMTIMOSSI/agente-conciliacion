# Agente de conciliación: core vs contabilidad

Un agente de IA que investiga **por qué no cierra** la cartera de préstamos del core contra el mayor contable. Encuentra las causas, cuantifica cada una con evidencia, informa lo que no puede explicar y propone ajustes **como borrador** para que los apruebe una persona. Nunca contabiliza.

La pregunta de diseño no fue "cómo meto IA" sino **dónde aporta y dónde alcanza con SQL**, y se responde con evals contra una línea base sin agente.

> Datos 100% sintéticos y reproducibles. El manual contable es de redacción propia.

**Demo:** [visor de investigaciones](https://cmtimossi.github.io/agente-conciliacion/demo/) (también en `docs/demo/index.html`) · **Caso de estudio:** [una página](docs/06-caso-de-estudio.md)

## Cómo funciona

```mermaid
flowchart LR
    A[Cierre] --> B["1. SQL<br/>diferencia por cuenta<br/>+ chequeos C1–C5"]
    B -- sin diferencia o SQL explica todo --> Z[Fin, costo 0]
    B -- queda algo sin explicar --> C["2. Agente<br/>LLM + 6 herramientas<br/>de solo lectura + manual"]
    C --> D{"Validación<br/>en código"}
    D -- no cuadra o falta evidencia --> C
    D -- ok --> E["Informe<br/>causas + evidencia + residuo"]
    C -. borradores .-> F["3. Persona<br/>aprueba o rechaza ajustes"]
```

| Capa | Qué hace | Por qué ahí |
|---|---|---|
| SQL | Diferencias y causas con regla fija (C1–C5) | Exacto, gratis, auditable |
| Agente | Investiga lo que SQL no explica: causas combinadas, parametría contra el manual, causas no previstas | El camino depende de lo que encuentra |
| Persona | Aprueba los ajustes | La responsabilidad contable no se delega |

El loop del agente está escrito a mano, sin framework, para que se entienda: [cómo funciona, pieza por pieza](docs/04-como-funciona-el-agente.md).

## Por qué confiar en el resultado

| Riesgo | Control | ¿Depende del modelo? |
|---|---|---|
| Escribe en la contabilidad | Rol de Postgres de solo lectura | No |
| SQL arbitrario | No hay herramienta de SQL libre, solo filtros | No |
| Informe que no cuadra o sin evidencia | Validación en código; si falla, el modelo corrige | No |
| Evidencia falsa ("no contabilizada" citando asientos que sí existen) | Cada referencia se verifica en la base y tiene que respaldar el tipo de causa | No |
| Investiga o gasta sin fin | Topes por llamada (tokens de salida, timeout), por investigación (pasos, tokens, tiempo, USD) y por corrida de evals (USD); bucles detectados | No |
| Consulta que cuelga la base | `statement_timeout` en el rol del agente | No |
| Inventa causas | Residuo como respuesta válida + casos trampa en las evals | Se mide |

Detalle de todos los guardrails, etapa por etapa: [docs/04](docs/04-como-funciona-el-agente.md#guardrails-por-etapa).

## Evaluación

12 escenarios con respuesta conocida, incluidos casos trampa y una **causa que ningún chequeo prevé** (E12: un asiento por un importe distinto del de la operación). E11 (reversa en otro período) empezó como causa no prevista y pasó a ser el chequeo C5 cuando el agente local no la encontraba: es el ciclo esperado, donde lo que se repite pasa a SQL (ver [docs/08](docs/08-iteraciones.md)). El agente solo se llama donde SQL deja residuo (E5, E7, E10 y E12). Cada escenario del agente corre 3 veces. El acierto es estricto: tipo, cuenta y monto correctos, sin causas de más y con el residuo esperado.

| | Solo SQL | Con agente (`qwen2.5:7b` local) |
|---|---|---|
| Escenarios resueltos | **9/12** | *pendiente de la corrida real* |
| Falla en | E5 parametría · E7 combinada | |

Resultados completos: [evals/](evals/). Límite declarado: 12 escenarios sirven para encontrar patrones de falla, no para afirmar un porcentaje de precisión.

## Cómo correrlo

Requisitos: Python 3.10+, el Postgres del proyecto RAG levantado con Docker (o cualquier Postgres 14+), y [Ollama](https://ollama.com) con `qwen2.5:7b` (o una API key de Claude).

```powershell
git clone https://github.com/CMTIMOSSI/agente-conciliacion
cd agente-conciliacion
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env          # completar DB_PASSWORD y AGENTE_DB_PASSWORD
ollama pull qwen2.5:7b

python -m conciliacion esquema      # crea el esquema y el rol del agente
python -m conciliacion datos        # genera y verifica los 12 escenarios
python -m pytest -q                 # 113 tests: usan Postgres, no el modelo (recrean el esquema)
python -m conciliacion verificar    # base, Ollama, modelo y manual: todo responde
```

| Para | Comando |
|---|---|
| Ver una investigación narrada paso a paso | `python -m conciliacion demo E12` |
| Informe solo SQL de un escenario | `python -m conciliacion cargar E7` y `python -m conciliacion conciliar` |
| Evals completas (deja trazas, resultados y análisis) | `python -m conciliacion evals` |
| Prueba rápida de evals | `python -m conciliacion evals --escenarios E5 E7 E10 E12 --repeticiones 1` |
| Análisis de errores de la última corrida | `python -m conciliacion analizar` |
| Regenerar el visor | `python -m conciliacion visor` |
| Revisar y aprobar ajustes | `python -m conciliacion ajustes --aprobar AJ-1-001` |

Para que el agente busque en el manual por significado (pgvector): subir `docs/manual/Manual_imputacion_prestamos.pdf` a la carpeta de Drive del proyecto RAG, correr la ingesta de n8n y poner `MANUAL_BACKEND=pgvector`.

### Publicar el visor
GitHub → Settings → Pages → *Deploy from a branch* → `main` y carpeta `/docs`. Queda en `https://cmtimossi.github.io/agente-conciliacion/demo/`.

## Documentación

| | |
|---|---|
| [01 Definición](docs/01-definicion.md) | Problema, usuarios, caso de uso, qué hace y qué no hace el agente |
| [02 Spec](docs/02-spec.md) | El contrato: alcance, datos, causas, herramientas, evals, criterios de aceptación |
| [03 Backlog](docs/03-backlog.md) | Historias por etapa, con criterio de aceptación y estado |
| [04 Cómo funciona](docs/04-como-funciona-el-agente.md) | El loop y los guardrails, con orden de lectura del código |
| [05 Decisiones](docs/05-decisiones.md) | Qué se eligió, por qué, alternativas válidas y costo |
| [06 Caso de estudio](docs/06-caso-de-estudio.md) | Una página para entrevistas |
| [07 Guion de demo](docs/07-guion-demo.md) | Demo de 5 minutos y preguntas frecuentes |
| [08 Iteraciones](docs/08-iteraciones.md) | Cada corrida real: qué falló, qué se cambió y qué pasó |

## Estructura

```
conciliacion/   escenarios · deterministico (SQL) · herramientas · manual (RAG) · prompts
                agente (el loop) · llm (Ollama / Claude) · evals · analisis · trazas · visor
sql/            esquema y rol de solo lectura
tests/          113 tests: datos, chequeos, herramientas, loop, guardrails, evals, visor, CLI
docs/           documentación, manual (md y PDF) y demo (visor)
evals/          resultados por modelo y análisis de errores
trazas/         registro de cada investigación
```

## Limitaciones

- Datos sintéticos: un producto, una moneda, sin intereses. El mundo real es más sucio.
- El manual sintético tiene 10 páginas: el RAG demuestra la técnica, pero su valor real aparece con manuales largos.
- Los tests prueban la mecánica con un modelo simulado. La calidad del razonamiento solo la miden las evals con el modelo real.
- C5 usa "día siguiente" y no "día hábil siguiente": con fines de semana y feriados daría falsos positivos en datos reales.
- Cuando SQL explica todo, los ajustes no los propone el agente; si hacen falta, pueden salir de reglas fijas del manual.
