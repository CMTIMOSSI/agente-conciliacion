# 06 · Caso de estudio (una página, para entrevistas)

## El problema
Al cierre contable, la cartera de préstamos del core no coincide con el mayor. Hoy un analista cruza tablas, historiales y el manual a mano. Cuando hay varias causas combinadas, encontrar una no cierra la diferencia, y la investigación depende de la experiencia de quien la hace.

## La pregunta que guió el diseño
**¿Dónde aporta un agente de IA y dónde alcanza con SQL?** No se trataba de poner IA en todo, sino de medir dónde hace la diferencia.

## La solución
Un sistema en tres capas:
1. **SQL:** calcula la diferencia por cuenta y corre los chequeos conocidos. Sin diferencia, no se llama a la IA.
2. **Agente:** investiga lo que SQL no explica, con herramientas de solo lectura y el manual contable (RAG). Cada causa lleva evidencia; lo que no puede explicar lo informa como residuo.
3. **Persona:** aprueba o rechaza los ajustes propuestos. El sistema nunca contabiliza.

## Lo que lo hace confiable
- **No puede escribir en la contabilidad:** lo garantiza un permiso de la base de datos, no una instrucción al modelo.
- **No puede entregar un informe que no cuadra:** el código valida el cuadre y la evidencia, y si falla le devuelve el error al modelo.
- **No puede investigar sin fin:** tiene un presupuesto de pasos.
- **Todo queda trazado:** cada consulta y cada razonamiento se guardan y se ven en un visor.

## Cómo se midió
12 escenarios con respuesta conocida, incluidos casos trampa (un duplicado que no lo es, una diferencia que no tiene explicación) y una **causa que ningún chequeo prevé** (E12). Cada escenario se corre 3 veces y se compara contra la línea base sin agente. El agente solo se llama donde SQL deja residuo.

| | Solo SQL | Con agente |
|---|---|---|
| Escenarios resueltos | 9/12 | *completar con la corrida real* |
| Dónde falla | parametría (E5), combinada (E7), no prevista (E12) | *completar* |
| Costo por escenario | 0 | *completar* |
| Tiempo por escenario | menos de 1 s | *completar* |

## Qué pasó al correrlo de verdad (iteraciones)
Detalle completo en [08 Iteraciones](08-iteraciones.md). En resumen, con `qwen2.5:7b` en CPU:
1. **Primera corrida: inventó un culpable.** Citó asientos contabilizados como prueba de una "operación no contabilizada", y la validación de forma lo aceptó. **Arreglo en código, no en el prompt:** la evidencia se verifica contra la base y tiene que respaldar el tipo de causa.
2. **Segunda corrida: otro culpable inventado** ("parametría incorrecta" con una parametría correcta). Se extendió la verificación. Desde entonces el agente **no sabe, pero no miente**: lo no explicado queda como residuo.
3. **Prompt y herramientas mejores no alcanzaron:** el modelo ignoró instrucciones, inventó ids y no buscó fuera del período. Es un límite del modelo de 7B, no del diseño.
4. **La causa se pasó a SQL (C5)**, y apareció algo importante: el agente, **recibiendo la respuesta del SQL, la clasificaba mal**. Con un modelo débil, el híbrido quedaba peor que el SQL solo. **Arreglo:** el agente solo se llama para lo que SQL no explica.
5. Se agregó una causa no prevista nueva (E12) para seguir midiendo lo que justifica al agente.

## Qué aprendí *(completar con las corridas de E5, E7, E10 y E12)*
- La veracidad se garantiza en código, no en el prompt.
- Un agente que recibe una respuesta resuelta puede empeorarla: el diseño tiene que decidir cuándo NO llamarlo.
- *Dónde aportó el agente y dónde no, con números.*
- *Local vs nube: cuánto se pierde con un modelo chico, medido.*

## Qué haría para llevarlo a producción
- Datos reales anonimizados y un set de evals construido con casos históricos de cierres.
- Evals en CI: no se despliega un cambio de prompt o de modelo que empeore los resultados.
- Observabilidad: trazas centralizadas (Langfuse o similar), costo y latencia por cierre.
- Permisos: un rol por entorno y auditoría de cada consulta.
- Adopción: empezar en modo "copiloto" (el analista ve la investigación y decide) y medir el tiempo ahorrado antes de dar más autonomía.

## Mi rol
Definí el problema y el alcance, elegí qué va en SQL y qué en el agente, diseñé los guardrails y el criterio de evaluación, y construí con asistencia de IA siguiendo un SDLC: spec → backlog → etapas con tests → evals → iteración.
