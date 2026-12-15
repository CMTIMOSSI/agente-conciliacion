# 01 · Definición del producto

> Etapa SDLC: **análisis**. Qué problema se resuelve, para quién y cómo se sabe que está resuelto. No habla de tecnología.

## Problema

Al cierre contable mensual, el saldo de la cartera de préstamos del **core bancario** (el inventario operativo: qué cuotas están vigentes y cuáles vencidas) no coincide con el saldo de las cuentas contables del **mayor**.

Hoy un analista investiga cada diferencia a mano:
1. Identifica la cuenta y el monto de la diferencia.
2. Cruza el mayor con el core, el historial de estados y el manual de imputación.
3. Arma una hipótesis, la verifica y, si no cierra el monto, busca otra causa.
4. Propone asientos de ajuste y los documenta para auditoría.

Es lento, depende de la experiencia de la persona y, cuando hay **varias causas combinadas**, encontrar una sola no cierra la diferencia.

## Usuarios

| Usuario | Qué necesita |
|---|---|
| Analista de conciliación | Saber por qué no cierra y con qué evidencia, sin cruzar tablas a mano |
| Responsable contable | Aprobar o rechazar ajustes con la evidencia a la vista |
| Auditoría | Trazabilidad: cada causa con sus asientos, operaciones y la regla del manual |

## Caso de uso principal

**Investigar las diferencias de un cierre.**

1. El analista ejecuta la conciliación del cierre.
2. El sistema calcula la diferencia por cuenta (mayor − core) y corre los chequeos conocidos.
3. Si no hay diferencia, termina: no hay nada que investigar.
4. Si hay diferencia, el agente la investiga y entrega un informe por cuenta: causas, monto de cada una, evidencia y residuo no explicado.
5. Para las causas que lo requieren, el agente deja **borradores** de asientos de ajuste.
6. El responsable aprueba o rechaza cada borrador. **El sistema nunca contabiliza.**

## Qué hace el agente (y qué no)

| Hace | No hace |
|---|---|
| Consulta el mayor, el core, el historial y la parametría con herramientas de solo lectura | Escribir en el mayor ni ejecutar SQL libre |
| Consulta el manual de imputación (RAG) para saber cuál es la cuenta correcta | Inventar causas para que cierre el monto |
| Combina varias causas y cuantifica cada una | Seguir investigando sin límite (máximo de pasos) |
| Informa el residuo que no pudo explicar | Aprobar sus propios ajustes |
| Propone ajustes como borrador | Decidir sobre asientos manuales: los marca para revisión |

## Por qué un agente y no solo un workflow

Las causas **conocidas y con regla fija** (C1–C5) se detectan con SQL, que es más barato, exacto y auditable. Eso no lo hace el agente.

El agente se justifica donde **el camino depende de lo que se encuentra**:
- Causas que se detectan solo cruzando datos con el manual (parametría incorrecta).
- Causas combinadas que hay que separar y cuantificar.
- **Causas no previstas**, que ningún chequeo cubre (escenario E12).

Y solo se lo llama cuando SQL deja algo sin explicar: si los chequeos explican toda la diferencia, el agente no se usa.
- Decidir qué no se puede explicar, y decirlo.

La evaluación compara **solo workflow** contra **híbrido** sobre los mismos escenarios, para mostrar con datos dónde aporta el agente y dónde no hace falta.

## Criterios de éxito (de negocio)

- Ninguna causa informada sin evidencia.
- Lo explicado + el residuo = la diferencia, siempre.
- Cero falsos culpables en los casos sin causa (E8, E9, E10).
- Ningún camino del sistema escribe en la contabilidad.
