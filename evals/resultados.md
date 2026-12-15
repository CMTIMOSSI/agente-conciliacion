# Resultados de evals — solo workflow
_Generado: 2026-12-15 15:14_

| Esc. | Descripción | Modo | Aciertos | Falsos culpables | Errores | Pasos | Costo USD | Latencia s |
|---|---|---|---|---|---|---|---|---|
| E1 | Cambio de estado durante el cierre | workflow | 1/1 | 0 | 0 | 0.0 | 0.0000 | 0.0 |
| E2 | Duplicado sin reversar | workflow | 1/1 | 0 | 0 | 0.0 | 0.0000 | 0.0 |
| E3 | Operación no contabilizada | workflow | 1/1 | 0 | 0 | 0.0 | 0.0000 | 0.0 |
| E4 | Asiento manual sin correlato | workflow | 1/1 | 0 | 0 | 0.0 | 0.0000 | 0.0 |
| E5 | Parametría contable incorrecta | workflow | 0/1 | 0 | 0 | 0.0 | 0.0000 | 0.0 |
| E6 | Combinada: duplicado + cambio de estado | workflow | 1/1 | 0 | 0 | 0.0 | 0.0000 | 0.0 |
| E7 | Combinada: no contabilizada + parametría incorrecta | workflow | 0/1 | 0 | 0 | 0.0 | 0.0000 | 0.0 |
| E8 | Duplicado legítimo (trampa) + no contabilizada | workflow | 1/1 | 0 | 0 | 0.0 | 0.0000 | 0.0 |
| E9 | Sin diferencia | workflow | 1/1 | 0 | 0 | 0.0 | 0.0000 | 0.0 |
| E10 | Residuo inexplicable con las herramientas | workflow | 1/1 | 0 | 0 | 0.0 | 0.0000 | 0.0 |
| E11 | Reversa contabilizada en otro período (la detecta C5) | workflow | 1/1 | 0 | 0 | 0.0 | 0.0000 | 0.0 |
| E12 | Causa no prevista: asiento por un importe distinto del de la operación | workflow | 0/1 | 0 | 0 | 0.0 | 0.0000 | 0.0 |

## Totales por modo

| Modo | Escenarios resueltos (todas las corridas) | Costo total USD |
|---|---|---|
| workflow | 9/12 | 0.0000 |

_Límite: 12 escenarios sirven para encontrar patrones de falla, no para afirmar un porcentaje de precisión._