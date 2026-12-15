# Instrucciones para Claude Code en este repo

Proyecto de portfolio: agente que investiga diferencias de conciliación core vs mayor. Leer primero
`README.md`, `docs/04-como-funciona-el-agente.md` y `docs/08-iteraciones.md`.

## Entorno (Windows, PowerShell)
- Activar el entorno antes de cualquier comando: `.\.venv\Scripts\Activate.ps1`
- Postgres corre en Docker (`rag-local`); Ollama local con `qwen2.5:7b`. Chequeo: `python -m conciliacion verificar`
- Tests (no usan el modelo, recrean el esquema): `python -m pytest -q`

## Cómo trabajar: análisis de errores e iteraciones
1. Correr: `python -m conciliacion demo E12` (o `evals --escenarios E5 E7 E10 E12 --repeticiones 1`: son los únicos donde se llama al agente). En CPU cada escenario tarda ~10 min: no cortarlo.
2. Leer la traza y clasificar la falla en el PRIMER punto donde se rompe (ver `conciliacion/analisis.py`).
3. Hacer UN solo cambio por iteración (prompt, descripción de herramienta, verificación o modelo). Nunca varios juntos.
4. Correr `python -m pytest -q`: todo tiene que pasar. Si el cambio es de código, agregar un test.
5. Volver a correr el mismo escenario y anotar en `docs/08-iteraciones.md`: corrida, falla, causa, cambio, resultado. Con números reales, sin inventar.
6. Commit con mensaje "Iteración N: ..." y push.

## Reglas
- No debilitar ningún guardrail (topes de tokens, pasos, tiempo, USD; rol de solo lectura; verificación de evidencia) para que un escenario "pase".
- No tocar las respuestas esperadas (`escenarios.py`) para que un escenario pase.
- No subir `.env` ni `trazas/` (salvo `trazas/ejemplos/`).
- No usar la API paga de Claude sin que la usuaria lo pida (`LLM_PROVEEDOR=ollama`).
- Si después de 3 iteraciones un escenario no mejora, frenar y resumir hallazgos en lugar de seguir probando.
- Respuestas en español, cortas.
