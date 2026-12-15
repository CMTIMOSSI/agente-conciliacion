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
