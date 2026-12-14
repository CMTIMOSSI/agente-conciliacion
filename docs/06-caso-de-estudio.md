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
11 escenarios con respuesta conocida, incluidos casos trampa (un duplicado que no lo es, una diferencia que no tiene explicación) y una **causa que ningún chequeo prevé**. Cada escenario se corre 3 veces y se compara contra la línea base sin agente.

| | Solo SQL | Con agente |
|---|---|---|
| Escenarios resueltos | 8/11 | *completar con la corrida real* |
| Dónde falla | parametría (E5), combinada (E7), no prevista (E11) | *completar* |
| Costo por escenario | 0 | *completar* |
| Tiempo por escenario | menos de 1 s | *completar* |

## Qué aprendí *(completar después de las corridas reales)*
- *Dónde aportó el agente y dónde no.*
- *Qué falla encontró el análisis de errores y qué cambio la corrigió.*
- *Local vs nube: cuánto se pierde con un modelo de 7B.*

## Qué haría para llevarlo a producción
- Datos reales anonimizados y un set de evals construido con casos históricos de cierres.
- Evals en CI: no se despliega un cambio de prompt o de modelo que empeore los resultados.
- Observabilidad: trazas centralizadas (Langfuse o similar), costo y latencia por cierre.
- Permisos: un rol por entorno y auditoría de cada consulta.
- Adopción: empezar en modo "copiloto" (el analista ve la investigación y decide) y medir el tiempo ahorrado antes de dar más autonomía.

## Mi rol
Definí el problema y el alcance, elegí qué va en SQL y qué en el agente, diseñé los guardrails y el criterio de evaluación, y construí con asistencia de IA siguiendo un SDLC: spec → backlog → etapas con tests → evals → iteración.
