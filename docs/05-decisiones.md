# 05 · Decisiones de diseño

> Una decisión por bloque: qué se eligió, por qué, qué alternativas eran válidas y qué costo tiene.
> Formato ADR (Architecture Decision Record) resumido.

## D1. Arquitectura híbrida: SQL primero, agente después

- **Decisión:** las diferencias y las causas con regla fija (C1–C5) se calculan en SQL. El agente solo investiga lo que queda sin explicar: si los chequeos explican toda la diferencia, no se lo llama (iteración 6).
- **Por qué:** SQL es exacto, barato y auditable. Un LLM es caro, lento y variable. Usarlo para algo que una consulta resuelve es mal diseño.
- **Alternativas válidas:**
  - *Solo workflow:* resuelve 9 de 12 escenarios. Es la línea base y en muchos equipos es suficiente.
  - *Solo agente:* más simple de armar, pero paga tokens por lo obvio y puede fallar en lo trivial.
- **Costo:** dos caminos para mantener. Se compensa porque las evals miden dónde aporta cada uno.

## D2. Loop agéntico escrito a mano (sin framework)

- **Decisión:** el loop LLM → herramientas → LLM está en `agente.py`, en unas 100 líneas.
- **Por qué:** para entender qué hace un framework por debajo (historial, ejecución de herramientas, límites, salida estructurada) y poder explicarlo.
- **Alternativas válidas:**
  - *LangGraph:* conviene con estado persistente, pausas humanas en medio del loop o varios agentes.
  - *Claude Agent SDK / OpenAI Agents SDK:* menos código, pero atado a un proveedor.
  - *Nodo AI Agent de n8n:* rápido para prototipar, con menos control sobre la validación.
- **Costo:** cosas que un framework trae resueltas (streaming, reintentos, persistencia) hay que escribirlas si hacen falta.

## D3. Herramientas con parámetros, sin SQL libre

- **Decisión:** 6 herramientas de lectura con filtros (cuenta, fecha, referencia, importe). No existe una herramienta para "ejecutar SQL".
- **Por qué:** el modelo elige filtros y no escribe consultas. Elimina la inyección SQL, las consultas costosas y los resultados imposibles de auditar.
- **Alternativa válida:** *text-to-SQL*, que es más flexible para preguntas abiertas de analistas. Para un proceso de cierre con preguntas conocidas, la flexibilidad no paga el riesgo.
- **Costo:** si una investigación necesita un cruce que ninguna herramienta ofrece, el agente no puede hacerlo. Se agrega una herramienta, a propósito y con test.

## D4. Guardrails en la base de datos, no en el prompt

- **Decisión:** el agente se conecta con un rol de Postgres que solo lee, y solo puede insertar borradores de ajuste. No ve las respuestas de las evals.
- **Por qué:** una instrucción en el prompt es una sugerencia; un permiso de la base es una garantía. Lo que se puede garantizar en código o en la base no se le pide al modelo.
- **Alternativa válida:** validar cada acción en el código antes de ejecutarla. Es complementario, y se hace también (validación del informe).
- **Costo:** dos credenciales para administrar.

## D5. Informe final como herramienta, validado con Pydantic y reglas de negocio

- **Decisión:** el modelo entrega el informe llamando a `entregar_informe`. El código valida el esquema, el cuadre por cuenta, la evidencia obligatoria y que la diferencia sea la real. Si falla, le devuelve el error y el modelo corrige (hasta 3 veces). Si no lo logra, todo queda como residuo.
- **Por qué:** un informe contable que no cuadra no se entrega. La validación mecánica convierte "el modelo suele hacerlo bien" en "nunca sale mal".
- **Alternativas válidas:** *structured outputs* del proveedor (garantiza el formato, no el cuadre), o pedir JSON en texto y parsearlo (frágil con modelos chicos).
- **Costo:** algunas vueltas extra cuando el modelo se equivoca.
- **Agregado después de la primera corrida real:** la evidencia también se verifica contra la base (`verificacion.py`). El modelo había citado asientos contabilizados como prueba de una "operación no contabilizada", y la validación de forma lo aceptó. Ahora cada referencia tiene que existir y respaldar el tipo de causa. Ver [08 Iteraciones](08-iteraciones.md).

## D6. Modelo local por defecto (Ollama), intercambiable con Claude

- **Decisión:** `qwen2.5:7b` en Ollama por defecto; Claude por API con un cambio en `.env`.
- **Por qué:** datos contables reales no deberían salir de la entidad, y el costo es fijo. La interfaz común permite medir con las mismas evals qué se pierde en calidad.
- **Alternativas válidas:** *Claude o GPT por API*, con mejor selección de herramientas y razonamiento, y costo de centavos por escenario. Es la opción natural si los datos pueden salir, o si se usa un despliegue privado del proveedor.
- **Costo:** en CPU, un modelo de 7B tarda minutos por escenario y elige herramientas peor que uno grande. Se mide, no se supone.

## D7. Manual por RAG (búsqueda), no pegado en el prompt

- **Decisión:** el agente consulta el manual con `buscar_manual`: local por palabras clave o pgvector (el RAG del proyecto anterior).
- **Por qué:** los manuales reales tienen cientos de páginas. El agente tiene que buscar la regla y citar la página.
- **Honestidad:** el manual sintético tiene 10 páginas y entraría en el prompt. Se usa RAG para demostrar la técnica; el valor real aparece con manuales largos.
- **Costo:** si la búsqueda trae la página equivocada, el agente razona sobre la regla equivocada. Por eso cita la página: se puede auditar.

## D8. Datos sintéticos con un generador reproducible

- **Decisión:** una cartera base que concilia perfecto, más causas inyectadas con préstamos dedicados. Semilla fija.
- **Por qué:** cada escenario tiene una respuesta conocida al centavo, sin datos confidenciales. Los tests verifican que cada escenario genera exactamente la diferencia esperada.
- **Alternativa válida:** datos reales anonimizados, más realistas. No tienen respuesta conocida y requieren permisos.
- **Costo:** el mundo sintético es más limpio que el real. La regla es no confundir "funciona acá" con "funciona en producción".

## D9. Evals estrictas, repetidas y con línea base

- **Decisión:** acierto = tipo, cuenta y monto correctos, sin causas de más y con el residuo esperado. 3 corridas por escenario. Siempre comparado con el modo solo workflow.
- **Por qué:** un agente que acierta 2 de 3 veces no es confiable en un cierre. Y sin línea base no se puede decir si el agente aporta.
- **Alternativa válida:** *LLM como juez* para evaluar la calidad de las descripciones. Sirve para texto libre; acá los montos se comparan exactos, que es más barato y más confiable.
- **Costo:** 12 escenarios no dan un porcentaje de precisión: sirven para encontrar patrones de falla. Está declarado.

## D10. Humano en el control de los ajustes

- **Decisión:** el agente propone ajustes como borrador; una persona los aprueba o rechaza. Aprobar tampoco contabiliza.
- **Por qué:** en contabilidad, la responsabilidad no se delega. El agente acelera la investigación; la decisión sigue siendo humana.
- **Alternativa válida:** autoaprobar ajustes chicos bajo un umbral. Es razonable cuando haya historial de aciertos medido, no antes.

## D11. Presupuesto en cada nivel: llamada, investigación y corrida

- **Decisión:** topes de tokens de salida por llamada; de pasos, tokens, tiempo y dólares por investigación; y de dólares por corrida de evals. Todos configurables y con test.
- **Por qué:** un agente es un loop que llama a un servicio que cobra por uso. Sin topes, un modelo trabado o en bucle gasta sin límite. Se aprendió en la primera corrida real: sin tope de salida, una sola llamada superó los 15 minutos.
- **Alternativas válidas:** límites del proveedor (cuotas de la cuenta de la API), útiles como última red, pero cortan todo y no permiten entregar lo verificado. También un *gateway* de LLM (LiteLLM, Portkey) con presupuesto por equipo: es lo correcto con varios agentes en producción.
- **Costo:** si un tope es muy bajo, corta investigaciones válidas. Por eso, al cortar, el informe dice qué tope se agotó.

## D12. Visor estático para la demo

- **Decisión:** un HTML autocontenido, generado a partir de las trazas, publicable en GitHub Pages.
- **Por qué:** una demo en vivo con un modelo local tarda minutos y puede fallar. El visor muestra corridas reales, funciona sin internet y se abre desde el celular.
- **Alternativa válida:** *LangSmith, Langfuse o Phoenix* para trazabilidad en producción. Son la opción correcta con varios usuarios y monitoreo continuo; para un portfolio, agregan infraestructura sin agregar comprensión.
