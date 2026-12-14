# 07 · Guion de demo (5 minutos) y preguntas de entrevista

## Antes de la entrevista
- Tener abierto el visor (GitHub Pages o `docs/demo/index.html`) en E11 y en E7.
- Si hay demo en vivo: `python -m conciliacion verificar` antes, y `demo E11` ya corrido. Con un modelo local tarda minutos: mostrar la traza ya generada y, si hay tiempo, correr uno en paralelo.

## Guion

**1. El problema (30 s)**
"Al cierre, la cartera del core no coincide con el mayor. Un analista lo investiga a mano. Lo interesante es que muchas veces hay varias causas mezcladas."

**2. La decisión de diseño (60 s)** — mostrar el diagrama del README.
"Lo primero que decidí es qué no hace la IA. Las diferencias y las causas con regla fija van en SQL: es exacto y gratis. El agente entra solo donde el camino depende de lo que encuentra. Y si no hay diferencia, no se lo llama."

**3. La línea base (30 s)** — vista Evals del visor.
"Con solo SQL se resuelven 8 de 11 escenarios. El agente se justifica si resuelve los otros sin romper estos."

**4. Una investigación (90 s)** — visor, E11.
"Este es el caso que ningún chequeo prevé. El agente ve −18.000 sin explicación, busca operaciones por ese importe, encuentra un cobro y su reversa, y ve que la reversa se contabilizó en diciembre. Va al manual, que dice que va con la fecha de la operación, y propone el ajuste como borrador." Mostrar el puente: la causa explica toda la diferencia.

**5. Por qué confiar (60 s)**
"No puede escribir en la contabilidad: es un permiso de la base, no una instrucción. No puede entregar un informe que no cuadra: lo valida el código. No puede investigar sin fin. Y si no sabe, lo dice: lo que no explica queda como residuo. Eso se mide con casos trampa."

**6. Cierre (30 s)**
"Lo construí siguiendo un SDLC, con tests y evals desde el principio. Lo que me llevo: la IA aporta donde hay que investigar, y el trabajo de diseño está en decidir dónde no ponerla y cómo medirla."

## Preguntas que te pueden hacer

**¿Por qué no hiciste todo con el agente?**
Porque lo que tiene regla fija se resuelve mejor en SQL: es exacto, barato y auditable. El agente es más caro y variable. La línea base mostró que SQL ya resuelve 8 de 11.

**¿Cómo evitás que invente?**
Con cuatro controles: evidencia obligatoria en cada causa, validación del cuadre en código, el residuo como respuesta válida y casos trampa en las evals (E8, E9, E10) que miden si inventa.

**¿Cómo sabés que funciona?**
Escenarios con respuesta conocida, 3 corridas cada uno, comparados con la línea base. Y un análisis de errores que clasifica cada falla en el primer punto donde se rompe.

**¿Por qué un modelo local?**
Porque los datos contables no deberían salir de la entidad y el costo es fijo. El modelo es intercambiable con Claude por configuración, y las mismas evals miden cuánto se pierde.

**¿Por qué no usaste LangGraph?**
Para entender el loop por dentro. Son unas 100 líneas. LangGraph conviene cuando hace falta estado persistente, pausas humanas a mitad del loop o varios agentes coordinados.

**¿Qué pasa si el agente se equivoca en producción?**
No contabiliza nada: propone borradores que aprueba una persona. Lo peor que puede pasar es una investigación inútil, y queda trazada para revisarla.

**¿Qué harías distinto con más tiempo?**
Evals con casos históricos reales, evals automáticas en CI y empezar en modo copiloto para medir el tiempo ahorrado antes de dar más autonomía.
