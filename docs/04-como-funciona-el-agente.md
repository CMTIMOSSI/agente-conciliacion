# 04 · Cómo funciona el agente (guía de lectura)

> Para leer con el código abierto al lado. Explica cada pieza, por qué está y qué pasaría sin ella.

## La idea en una frase

Un agente es **un loop**: el modelo mira lo que tiene, decide qué herramienta usar, el código la ejecuta y le devuelve el resultado, hasta que el modelo decide que terminó. Todo lo demás son **controles alrededor del loop**.

## Conceptos de IA agéntica y dónde están en el código

| Concepto | Qué es, en una línea | Dónde verlo |
|---|---|---|
| Tool use | El modelo no ejecuta nada: pide una herramienta y el código la ejecuta | `herramientas.py` (`DEFINICIONES` y `ejecutar`) |
| Loop agéntico | Pedir → ejecutar → devolver resultado, hasta que el modelo entrega | `agente.py`, función `investigar` |
| Workflow vs agente | Si el camino es fijo, alcanza con un workflow; si depende de lo que encuentra, agente | `deterministico.py` vs `agente.py` |
| Salida estructurada | El informe se entrega como una herramienta con esquema y se valida | `entregar_informe` + `modelos.py` |
| Guardrails | Controles que no dependen de que el modelo obedezca | `sql/02_rol_agente.sql`, validación y límites en `agente.py` |
| Human in the loop | La persona aprueba lo que tiene consecuencias | `proponer_ajuste` + comando `ajustes` |
| RAG | Buscar en documentos y darle al modelo solo lo relevante, con la fuente | `manual.py`, herramienta `buscar_manual` |
| Ventana de contexto | Lo que el modelo puede "ver" por llamada; si se llena, se pierde información | `compactar` en `agente.py` |
| Evals | Casos con respuesta conocida para medir si funciona, no para suponerlo | `evals.py`, `escenarios.py` |
| Línea base | Lo que se logra sin IA, para saber si la IA aporta | modo `workflow` en las evals |
| Análisis de errores | Clasificar cada falla en el primer punto donde se rompe, antes de cambiar nada | `analisis.py` |
| Observabilidad | Registrar qué hizo el agente y por qué, para auditar y depurar | `trazas.py`, `visor.py` |
| Local vs nube | Mismo agente con otro modelo: privacidad y costo contra calidad | `llm.py`, variable `LLM_PROVEEDOR` |

## Orden de lectura sugerido

| # | Archivo | Qué mirar | Analogía en PL/SQL |
|---|---|---|---|
| 1 | `sql/01_esquema.sql` | El modelo de datos | Las tablas del esquema |
| 2 | `conciliacion/escenarios.py` | Cómo se fabrica cada causa | Un script de carga de datos de prueba |
| 3 | `conciliacion/deterministico.py` | Diferencias y chequeos C1–C4 | Un paquete de conciliación batch |
| 4 | `conciliacion/herramientas.py` | Qué puede consultar el agente | Una API de procedimientos con parámetros, sin `EXECUTE IMMEDIATE` |
| 5 | `conciliacion/prompts.py` | Las instrucciones | El documento funcional que le darías a un analista nuevo |
| 6 | `conciliacion/agente.py` | **El loop** | Un `LOOP ... EXIT WHEN` con un contador |
| 7 | `conciliacion/llm.py` | Cómo se habla con Claude u Ollama | Un adaptador para dos proveedores |
| 8 | `conciliacion/evals.py` | Cómo se mide | Casos de prueba con resultado esperado |

## Las tres capas

```
Capa 1  DETERMINÍSTICA  (deterministico.py)   SQL: diferencias + chequeos C1-C4
            │  ¿hay diferencia?  No → fin, sin LLM, costo cero
            ▼  Sí
Capa 2  AGENTE          (agente.py)            LLM + herramientas de solo lectura
            │  informe validado + borradores de ajuste
            ▼
Capa 3  PERSONA         (python -m conciliacion ajustes)   aprueba o rechaza
```

**Principio:** lo que tiene regla fija va en SQL (barato, exacto, auditable). El LLM solo entra donde el camino depende de lo que encuentra.

## El loop, paso a paso (`agente.py`, función `investigar`)

```
1. Calcular diferencias en SQL.
   Sin diferencia → devolver informe vacío.            ← guardrail 1: no gastar sin motivo

2. Armar el pedido inicial: cierre, cuentas, diferencias y límite de pasos.

3. LOOP
     a. ¿Se agotó el presupuesto de pasos?
        Sí → ofrecer SOLO la herramienta entregar_informe y forzarla.   ← guardrail 2
     b. Llamar al LLM con: instrucciones + historial + herramientas.
     c. Si respondió texto sin herramienta → recordarle que entregue (máx. 2 veces).
     d. Por cada herramienta pedida:
          - entregar_informe → VALIDAR en código.                        ← guardrail 3
              válido   → guardar el informe (fin del loop)
              inválido → devolverle el error para que corrija (máx. 3)
          - cualquier otra   → ejecutar y devolver el resultado (o el error, como texto).
     e. Agregar los resultados al historial y volver a (a).

4. Si nunca entregó un informe válido → todo a residuo, marcado incompleto.  ← guardrail 4
   Nunca se inventa una explicación.
```

### Qué es "el historial" y por qué se compacta
El modelo no tiene memoria entre llamadas. En cada vuelta se le manda **toda la conversación**: el pedido, lo que pidió y lo que le devolvieron las herramientas. Cada fila devuelta se paga en todas las vueltas siguientes, y si se pasa la ventana de contexto, Ollama corta el principio sin avisar (a veces, las instrucciones).

Tres controles (`herramientas.py` y `compactar` en `agente.py`):
1. Las herramientas devuelven como máximo 40 filas, con totales calculados en SQL.
2. Un resultado de más de 6.000 caracteres se recorta y se le pide al modelo que filtre mejor.
3. Antes de cada llamada, los resultados viejos se recortan. Se conservan completos el primero (diferencias y hallazgos) y los 4 más recientes.

### Robustez con modelos locales
Los modelos chicos fallan de formas conocidas, y se corrigen en código:
- Mandan `"1"` en lugar de `1`, o `"35,000"`: se convierten según el esquema de la herramienta.
- Inventan parámetros: se ignoran y se le avisa al modelo en el resultado.
- Escriben la llamada en el texto (`<tool_call>{...}`) en lugar de usar el formato: se rescata.

### Por qué el informe final es una herramienta
`entregar_informe` tiene un esquema JSON. Que el modelo "llame" a esa herramienta es la forma más confiable de obtener una salida estructurada, y deja un único punto donde validar.

## Los guardrails y qué riesgo cubre cada uno

| Riesgo | Control | Dónde | ¿Depende del modelo? |
|---|---|---|---|
| Escribe en la contabilidad | Rol de Postgres sin permiso de escritura en el mayor | `sql/02_rol_agente.sql` | **No** |
| Ejecuta SQL arbitrario | No existe una herramienta de SQL libre: solo filtros | `herramientas.py` | **No** |
| Lee las respuestas de las evals | Rol sin permiso sobre `escenarios_esperados` | `sql/02_rol_agente.sql` | **No** |
| Aprueba sus propios ajustes | Rol sin permiso de `UPDATE` en ajustes | `sql/02_rol_agente.sql` | **No** |
| Investiga sin fin | Límite de pasos y entrega forzada | `agente.py` | **No** |
| Informe que no cuadra | Validación de cuadre por cuenta | `modelos.py` | **No** |
| Causa sin evidencia | `evidencia` obligatoria (mínimo 1) | `modelos.py` | **No** |
| Cambia la diferencia para que cierre | Se compara contra la diferencia real | `agente.py` | **No** |
| Inventa causas | Regla en el prompt + escenarios E8–E10 en las evals | `prompts.py`, evals | Sí: por eso se mide |
| Gasta sin motivo | Sin diferencia no se llama al LLM | `agente.py` | **No** |
| Pierde las instrucciones por contexto lleno | Resultados acotados y compactación del historial | `herramientas.py`, `agente.py` | **No** |

La columna de la derecha es la idea central: **todo lo que se puede garantizar en código o en la base, no se le pide al modelo**. El prompt solo cubre lo que no se puede verificar mecánicamente, y eso se mide con evals.

## Trazas: cada investigación es auditable

`investigar(..., traza=[])` registra cada decisión del modelo (lo que razonó y qué pidió), cada consulta con sus argumentos y su resultado, los rechazos de la validación y los tiempos. `demo` y `evals` las guardan en `trazas/` como JSON. A partir de ahí:
- `python -m conciliacion visor` las muestra paso a paso, con el puente de conciliación.
- `python -m conciliacion analizar` clasifica las fallas en el primer punto donde se rompe la investigación.

## Las herramientas

| Herramienta | Para qué | Decisión de diseño |
|---|---|---|
| `obtener_diferencias` | Punto de partida: diferencias + hallazgos C1–C4 | Los hallazgos son pistas: el prompt pide verificarlos |
| `buscar_asientos` | Mayor por cuenta, fecha, referencia, origen, importe | Devuelve totales por cuenta, así el modelo no suma |
| `buscar_operaciones_core` | Operaciones del core | Totales por tipo de evento (clave para la causa 5) |
| `historial_estados` | Cambios de estado con hora | Cruza con la hora de corte |
| `obtener_parametria` | Lo que el sistema tiene configurado | La descripción aclara que puede estar mal |
| `buscar_manual` | La fuente de verdad (RAG) | Local por palabras clave o pgvector |
| `proponer_ajuste` | Borrador para aprobación | La única escritura, y la base solo permite esa |
| `entregar_informe` | Salida final | Validada en código |

## Por qué no LangGraph (todavía)

El loop tiene unas 100 líneas. Escribirlo a mano obliga a entender qué hace un framework por debajo: historial, ejecución de herramientas, límites y salida estructurada. LangGraph agrega valor con estado persistente (retomar mañana), pausas para un humano en medio del loop y varios agentes coordinados. Este proyecto todavía no lo necesita. Queda en el backlog (5.6), para comparar.

## Cómo se agrega una causa nueva

1. En `escenarios.py`: una función `causa_xxx` que fabrica el caso y registra lo esperado con `libro.esperar(...)`.
2. Un escenario nuevo en `DESCRIPCIONES` y en `construir`.
3. Si tiene regla fija: un chequeo `c5_xxx` en `deterministico.py` (y desaparece del trabajo del agente).
4. Si no la tiene: nada más. El agente debería encontrarla como `otra`, y las evals dicen si lo logra.

## Qué no prueban los tests (y sí las evals)

Los tests usan un **LLM falso** con respuestas preparadas. Prueban la mecánica: que las herramientas funcionen, que se rechace un informe que no cuadra, que se respete el límite, que la base bloquee la escritura.

**No prueban si el modelo razona bien.** Eso lo dicen las evals con el modelo real: `python -m conciliacion evals`.
