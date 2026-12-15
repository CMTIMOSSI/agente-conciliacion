# 07 · Guion de demo (5 minutos) y preguntas de entrevista

## Antes de la entrevista
- Tener abierto el visor (GitHub Pages o `docs/demo/index.html`) en E12 y en E7.
- Si hay demo en vivo: `python -m conciliacion verificar` antes, y `demo E12` ya corrido. Con un modelo local tarda minutos: mostrar la traza ya generada y, si hay tiempo, correr uno en paralelo.

## Guion

**1. El problema (30 s)**
"Al cierre, la cartera del core no coincide con el mayor. Un analista lo investiga a mano. Lo interesante es que muchas veces hay varias causas mezcladas."

**2. La decisión de diseño (60 s)** — mostrar el diagrama del README.
"Lo primero que decidí es qué no hace la IA. Las diferencias y las causas con regla fija van en SQL: es exacto y gratis. El agente entra solo donde el camino depende de lo que encuentra. Y si no hay diferencia, no se lo llama."

**3. La línea base (30 s)** — vista Evals del visor.
"Con solo SQL se resuelven 9 de 12 escenarios. El agente solo se llama donde SQL deja algo sin explicar."

**4. Una investigación (90 s)** — visor, E12.
"Este es el caso que ningún chequeo prevé. Quedan +2.500 sin explicar. El agente mira las operaciones del mes con sus asientos y encuentra un cobro de 25.000 contabilizado por 22.500. Lo verifica, consulta el manual y propone el ajuste como borrador." Mostrar el puente: la causa explica toda la diferencia. *(Si la corrida real falla, mostrar eso: el informe queda como residuo y no inventa.)*

**4 bis. Lo que pasó cuando lo corrí de verdad (60 s)** — `docs/08-iteraciones.md`.
"La primera corrida real con un modelo local inventó un culpable: citó asientos contabilizados como prueba de una operación no contabilizada. No lo arreglé con el prompt: agregué una verificación en código que contrasta la evidencia con la base. Después vi que el agente, aun recibiendo la respuesta del SQL, la clasificaba mal, así que ahora solo se lo llama para lo que SQL no explica. Y una causa que el agente no lograba encontrar la convertí en un chequeo SQL. Ese es el ciclo: el agente investiga lo nuevo y lo que se repite pasa a reglas."

**5. Por qué confiar (60 s)**
"No puede escribir en la contabilidad: es un permiso de la base, no una instrucción. No puede entregar un informe que no cuadra: lo valida el código. No puede investigar sin fin. Y si no sabe, lo dice: lo que no explica queda como residuo. Eso se mide con casos trampa."

**6. Cierre (30 s)**
"Lo construí siguiendo un SDLC, con tests y evals desde el principio. Lo que me llevo: la IA aporta donde hay que investigar, y el trabajo de diseño está en decidir dónde no ponerla y cómo medirla."

## Preguntas que te pueden hacer

**¿Por qué no hiciste todo con el agente?**
Porque lo que tiene regla fija se resuelve mejor en SQL: es exacto, barato y auditable. El agente es más caro y variable. La línea base mostró que SQL ya resuelve 9 de 12.

**¿Cómo evitás que invente?**
Con cuatro controles: evidencia obligatoria en cada causa, validación del cuadre en código, el residuo como respuesta válida y casos trampa en las evals (E8, E9, E10) que miden si inventa.

**¿Cómo sabés que funciona?**
Escenarios con respuesta conocida, 3 corridas cada uno, comparados con la línea base. Y un análisis de errores que clasifica cada falla en el primer punto donde se rompe.

**¿Por qué un modelo local?**
Porque los datos contables no deberían salir de la entidad y el costo es fijo. El modelo es intercambiable con Claude por configuración, y las mismas evals miden cuánto se pierde.

**¿Por qué no usaste LangGraph?**
Para entender el loop por dentro. Son unas 100 líneas. LangGraph conviene cuando hace falta estado persistente, pausas humanas a mitad del loop o varios agentes coordinados.

**¿Qué hiciste cuando el agente falló?**
Análisis de errores: clasifiqué cada falla en el primer punto donde se rompía y cambié una sola cosa por iteración. Las fallas de veracidad las cerré en código (verificación de evidencia), porque el prompt no garantiza nada. Las de capacidad del modelo las documenté y moví esa causa a SQL. Está todo en el registro de iteraciones.

**¿Qué pasa si el agente se equivoca en producción?**
No contabiliza nada: propone borradores que aprueba una persona. Lo peor que puede pasar es una investigación inútil, y queda trazada para revisarla.

**¿Qué harías distinto con más tiempo?**
Evals con casos históricos reales, evals automáticas en CI y empezar en modo copiloto para medir el tiempo ahorrado antes de dar más autonomía.
