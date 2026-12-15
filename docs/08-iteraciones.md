# 08 · Registro de iteraciones

> Cada corrida real con el modelo, qué falló (en el primer punto donde se rompe), qué se cambió y qué pasó después.
> Regla: **un cambio por vez**, y volver a medir.

## Iteración 0 · Primera corrida: timeout (15/12/2026)

- **Corrida:** `demo E11` con `qwen2.5:7b` en CPU (notebook, 16 GB RAM).
- **Qué pasó:** la primera llamada al modelo superó los 15 minutos y se cortó por timeout, sin llegar a consultar ninguna herramienta.
- **Causa:** sin tope de tokens de salida, y sin streaming no había forma de ver si el modelo pensaba o estaba trabado.
- **Cambio:** tope de tokens por respuesta (2048), streaming con progreso y timeout entre fragmentos en lugar de total. Además, una auditoría completa de guardrails de gasto y tiempo (ver [docs/04](04-como-funciona-el-agente.md#guardrails-por-etapa) y la decisión D11).
- **Resultado:** cada decisión tarda entre 3 y 150 segundos; el modelo lee a unos 48 tokens/s y genera a unos 5,6 tokens/s.

## Iteración 1 · El agente inventa una causa (15/12/2026)

- **Corrida:** `demo E11`, 9 consultas, 11 minutos. **Falla.**
- **Esperado:** causa no prevista (`otra`), −18.000: una reversa de noviembre contabilizada en diciembre.
- **Informó:** `no_contabilizada` −18.000, con tres asientos **contabilizados** como evidencia. El signo también está al revés.
- **Primer punto donde se rompe (consulta 6):** buscó operaciones filtrando por `COBRO_VENCIDO` cuando eran cobros de cuotas vigentes; no encontró nada y concluyó que no había operaciones. Después nunca buscó reversas ni asientos fuera del período.
- **Otras fallas:** repitió `obtener_diferencias` dos veces (no entendió que una lista vacía de hallazgos significa "ningún chequeo lo explica"); consultó una cuota con un id inventado (12345).
- **Por qué pasó la validación:** comprobaba que hubiera evidencia como texto, no que fuera verdadera ni que respaldara la causa. **Era un hueco de guardrail**, independiente del modelo.
- **Cambio (uno solo):** verificación determinística de la evidencia (`verificacion.py`). Cada referencia citada tiene que existir y ser coherente con el tipo de causa. El informe de esta corrida ahora se rechaza con el motivo exacto, y el modelo tiene que corregir o dejar el monto como residuo.
- **Resultado:** *pendiente de volver a correr E11.*
- **Próximos cambios candidatos (de a uno):**
  1. Descripciones de herramientas: no filtrar por tipo de evento sin saberlo; explicar qué significa "sin hallazgos".
  2. Comparar con un modelo más capaz (Claude Haiku) para separar el límite del modelo del diseño.

**Lectura para entrevistas:** la primera corrida real encontró la falla más grave en contabilidad (un culpable inventado). El arreglo no fue "mejorar el prompt", sino un control en código que hace imposible esa clase de error, sin importar el modelo.

## Iteración 2 · Falso culpable por parametría (15/12/2026)

- **Corrida:** `demo E11` (con la verificación de la iteración 1), 8 consultas, 716 s. **Falla.**
- **Informó:** `parametria_incorrecta` −18.000, residuo 0. **El verificador lo aceptó.**
- **Primer punto donde se rompe (consultas 2-3):** repitió `obtener_diferencias` dos veces con `hallazgos_chequeos: []`. Después buscó solo el día 30/11, filtró por `COBRO_VENCIDO` y consultó el historial con `entidad_id=1311` (una cuenta, no una cuota). Nunca buscó reversas ni asientos fuera del período.
- **Por qué pasó la validación:** la regla de `parametria_incorrecta` solo pedía que el texto dijera "parametría" y "manual". La evidencia citada decía que COBRO_VENCIDO acredita 1312, **igual que el manual**: se contradecía a sí misma. Otro hueco de guardrail.
- **Cambio (uno solo):** la verificación compara la parametría configurada en la base con la imputación del manual (página 4). Si ningún evento difiere, se rechaza ("no hay parametría incorrecta"). Si alguno difiere, la evidencia tiene que nombrar ese evento. Hay 4 tests nuevos, entre ellos el informe real de esta corrida.
- **Resultado:** `demo E11`, 8 consultas, 751 s. Misma trayectoria hasta la entrega. El informe falso se rechazó y, tras 3 rechazos, toda la diferencia quedó como **residuo no explicado (−18.000)**. `falsos_culpables` pasó de 1 a 0. Sigue sin encontrar la causa (`no_encontro`): ahora el agente no sabe, pero ya no miente.

## Iteración 3 · Prompt: qué hacer sin hallazgos y dónde buscar (15/12/2026)

- **Corrida (antes):** la de la iteración 2 (residuo −18.000, 8 consultas, 751 s). La falla seguía en las consultas 2-3 y 5-6: repetía `obtener_diferencias`, usaba un id de cuenta como `entidad_id` y buscaba solo el día 30/11.
- **Cambio (uno solo, prompt):** en el paso 2 del método: "hallazgos vacíos = ningún chequeo explica la diferencia, no repitas `obtener_diferencias`"; buscar amplio antes de filtrar por tipo de evento; buscar también después de la fecha del cierre; `entidad_id` es una cuota o un préstamo, nunca una cuenta.
- **Resultado:** `demo E11`, 5 consultas, 263 s. **Sigue sin encontrar la causa** (residuo −18.000, 0 falsos culpables). El modelo ignoró las instrucciones: volvió a repetir `obtener_diferencias` (consulta 2), inventó `entidad_id=12345` (consultas 3 y 5) y buscó asientos hasta el 01/12, cuando la reversa está contabilizada el 02/12. Terminó antes (menos pasos) pero sin mejora en acierto.
- **Conclusión:** tres iteraciones sin que E11 pase. Según las reglas del repo, se frena acá.

## Resumen de las iteraciones 1-3 sobre E11

| Iteración | Cambio | Informe sobre E11 | Falsos culpables |
|---|---|---|---|
| 0 → 1 | Verificación de evidencia (código) | `no_contabilizada` falso, rechazado | 1 → 0 |
| 2 | Verificación de parametría vs. manual (código) | `parametria_incorrecta` falso, rechazado; residuo | 1 → 0 |
| 3 | Prompt: método de búsqueda | residuo, 5 consultas | 0 |

- **Lo que se logró:** el agente ya no puede afirmar una causa que los datos contradicen (dos clases de error cerradas por código). El monto queda honestamente como residuo.
- **Lo que no se logró:** encontrar la reversa (otra, −18.000). Las fallas de investigación (repetir consultas, ids inventados, no mirar fuera del período) persisten con `qwen2.5:7b`; indicar en el prompt no las corrigió.
- **Candidatos para seguir (decisión humana):** (a) comparar con un modelo más capaz (Haiku) para separar límite del modelo de límite del diseño — requiere API paga, solo si se pide; (b) una herramienta nueva para listar reversas / asientos con fecha contable posterior a la fecha de la operación; (c) un chequeo C5 determinístico de "operación con asiento en otro período".

## Iteración 4 · Trazabilidad operación → asiento en `buscar_operaciones_core` (15/12/2026)

- **Antes:** refactor sin cambio de comportamiento (commit `668925c`): la imputación del manual vive solo en `conciliacion/reglas_manual.py`. 90 tests pasaban antes y después.
- **Corrida (antes):** la de la iteración 3 (residuo −18.000, 5 consultas, 263 s). El modelo no buscaba reversas ni asientos fuera del 30/11.
- **Cambio (uno solo, herramienta):** cada operación de `buscar_operaciones_core` trae los asientos del mayor con su misma referencia, sin filtro de fecha (`nro_asiento`, `fecha_contable`, `origen` y líneas con `cuenta`, `debe`, `haber`, agrupadas por asiento). Solo datos: sin campos calculados ni herramienta específica de reversas. Descripción actualizada. Los totales pasaron al principio del JSON para que el recorte por tamaño (6000 caracteres) no los pierda. 3 tests nuevos (93 en total, todos pasan).
- **Resultado:** `demo E11`, 8 consultas, 624 s. **Sigue sin encontrar la causa** (residuo −18.000, 0 falsos culpables). No se corrió la regresión E3/E8/E10: la regla es correrla solo si E11 acierta.
- **Primer punto donde se rompe (consulta 3):** `buscar_operaciones_core(desde=2026-11-30 23:59, hasta=2026-11-30 23:59, entidad_id=1, tipo_evento=COBRO_VENCIDO)` → 0 operaciones. Con una ventana de un minuto, `entidad_id=1` y un tipo de evento adivinado, la herramienta nunca devolvió la reversa, así que **la información nueva no llegó a verse**.
- **Qué hizo el modelo con ella:** nada. Las dos consultas a `buscar_operaciones_core` (consultas 3 y 6) devolvieron listas vacías. Además repitió `obtener_diferencias` (consulta 2), intentó un informe `asiento_manual_sin_correlato` que la verificación rechazó, e inventó `entidad_id=12345` y `OP-123456` (consulta 6). Todo en el 30/11; nunca miró diciembre.
- **Conclusión:** cuatro iteraciones y E11 no pasa. El cuello de botella es cómo `qwen2.5:7b` formula las consultas (ventanas mínimas, ids inventados, filtros adivinados), no la falta de datos. Se frena. Candidatos (decisión humana): comparar con un modelo más capaz (API paga, solo si se pide) o un chequeo determinístico C5 de operaciones con asiento en otro período.

## Iteración 5 · Chequeo determinístico C5: fecha contable distinta de la regla (15/12/2026)

- **Decisión (de la usuaria):** tras 4 iteraciones sin que el agente encuentre la reversa, pasar la detección a SQL.
- **Cambio (uno solo, código):** `c5_fecha_contable_distinta_de_la_regla`. Compara la fecha contable de cada asiento de una operación del core con la regla del manual (página 5) y reporta los que cruzan el límite del período, con su efecto por cuenta. Tipo `otra`; la evidencia es la operación y el asiento. 11 tests nuevos (104 en total, todos pasan); sin falsos positivos en E1-E10.
- **Efecto sobre el diseño:** **E11 ya no es una causa que ningún chequeo prevé.** El modo solo SQL pasa de 8/11 a 9/11 (falla E5 y E7). No se tocaron las respuestas esperadas. Se sacó E11 de `test_causas_que_ningun_chequeo_ve`.
- **Corrida:** `demo E11` con el agente, 9 consultas, 405 s. **Falla** (residuo −18.000, 0 falsos culpables). La regresión E3/E8/E10 no se corrió porque E11 no acierta con el agente.
- **Primer punto donde se rompe:** el hallazgo C5 llegó al modelo en la consulta 1 (OP-5063, asiento 1063, efecto −18.000) y lo **entendió**: lo cita en su texto ("fecha contable 02/12; la regla del manual da 20/11"). Pero lo clasificó como `parametria_incorrecta` (esperado: `otra`), propuso un ajuste borrador (AJ-1-001) y entregó el informe tres veces **sin el campo `descripcion`**; Pydantic lo rechazó las tres veces y el agente quedó `incompleto`, con toda la diferencia como residuo.
- **Lectura:** ahora el límite no es investigar, es el formato y la clasificación. Dos candidatos para la iteración siguiente (de a uno): que el rechazo por campos faltantes nombre el campo en español y diga el valor a corregir, o aceptar el `tipo` del hallazgo cuando el modelo cita su evidencia.

## Iteración 6 · El agente solo investiga lo que SQL no explica (15/12/2026)

- **Problema que mostró la iteración 5:** en E11, C5 explicaba el 100% de la diferencia y aun así se llamó al agente, que recibió la causa resuelta y la clasificó mal. Con un modelo débil, el híbrido quedaba **peor** que el SQL solo.
- **Cambio (uno solo, código):** si los chequeos C1–C5 explican toda la diferencia (residuo 0 en todas las cuentas), no se llama al LLM y se devuelve el informe del SQL. Es la decisión D1 ("el agente solo donde SQL no alcanza") llevada a la ejecución; antes estaba solo en el documento.
- **Validación (sin modelo):** tests nuevos. E2 no llama al LLM y devuelve la causa de C2; E7, que tiene residuo, sí lo llama. Los tests de la mecánica del loop usan `solo_residuo=False` para seguir probándolo. 106 tests pasan.
- **Efecto:** el modo híbrido nunca queda por debajo del SQL en lo ya explicado y deja de gastar en esos casos. El agente se usa solo en E5, E7 y E10 (y en E12, cuando exista).
- **Costo:** los ajustes de las causas que explica SQL ya no los propone el agente. Si hacen falta, pueden salir de reglas fijas del manual (páginas 6 y 8): queda en el backlog.

## Iteración 7 · Rechazos de formato que dicen qué corregir (15/12/2026)

- **Problema (iteración 5):** el modelo entregó el informe tres veces sin el campo `descripcion`. El rechazo le devolvía el error crudo de Pydantic (largo, en inglés, con URLs), y no corrigió.
- **Cambio (uno solo, código):** los errores de formato se traducen a instrucciones cortas en español, por cuenta y por causa. Por ejemplo: "cuenta 1311, causa #1: falta el campo 'descripcion'. Tiene que ser una o dos oraciones que expliquen la causa." Igual para el tipo inválido, la evidencia vacía, los montos no numéricos y el cuadre.
- **Validación (sin modelo):** tests con el caso real de la iteración 5. 108 tests pasan.
- **Resultado con el modelo:** *pendiente: se mide en la próxima corrida de E5, E7 y E10.*

## E12 · Nuevo escenario de causa no prevista (15/12/2026)

- **Por qué:** con C5, E11 dejó de ser una causa que ningún chequeo prevé, que era el argumento central del agente. Hacía falta otro escenario que cumpla ese rol.
- **Causa:** el cobro OP-5059 (cuota 3154) es de 25.000 en el core, pero la interfaz lo contabilizó por 22.500 (asiento 1059). El asiento existe, tiene la fecha correcta y es uno solo, así que ningún chequeo C1–C5 lo ve. Diferencia en 1311: +2.500. Esperado: `otra`, +2.500.
- **Es descubrible con las herramientas:** una búsqueda de operaciones del mes muestra "importe 25000" al lado de "asiento 1059 | … | H 1311 22500". Para que entrara completa, se compactó el formato de los asientos (una línea por asiento): la búsqueda del mes completo pasó de recortarse en 6.000 caracteres a ocupar unos 4.800.
- **Línea base:** solo SQL, 9/12 (falla E5, E7 y E12).
- **Ojo para el futuro:** si E12 se vuelve frecuente, se convierte en un chequeo C6 (importe del asiento distinto del de la operación). Es el ciclo esperado: el agente descubre y lo repetido pasa a SQL.
