# Manual de imputación contable de préstamos

*Documento sintético, redactado para este proyecto. No corresponde a ninguna entidad real.*
*Versión 3.2 — vigente desde el 1 de enero de 2026.*

## Página 1 — Objetivo y alcance

Este manual define cómo se registran en la contabilidad (el mayor) los eventos de la cartera de préstamos personales en pesos. Es la fuente de verdad para la configuración de la parametría contable del sistema: cuando la parametría y este manual difieren, prevalece el manual y la parametría debe corregirse.

Alcance: préstamos personales (producto PERSONAL), moneda pesos, capital. El devengamiento de intereses, los cargos y los impuestos se tratan en el Manual de Intereses y Cargos y no forman parte de este documento.

Responsables: el área de Contabilidad es dueña de este manual. El área de Sistemas es responsable de que la parametría contable refleje lo que el manual indica. El área de Conciliaciones controla diariamente que el saldo del mayor coincida con el inventario del core.

## Página 2 — Plan de cuentas aplicable

| Cuenta | Nombre | Naturaleza | Se concilia contra el core |
|---|---|---|---|
| 1110 | Bancos — cuenta corriente BCRA | Deudora | No (se concilia contra extracto bancario) |
| 1311 | Préstamos personales — capital vigente | Deudora | Sí: capital de cuotas en estado vigente |
| 1312 | Préstamos personales — capital vencido | Deudora | Sí: capital de cuotas en estado vencida |

Regla de inventario: el saldo de la cuenta 1311 debe ser igual a la suma del capital de las cuotas en estado vigente en el core a la hora de la foto de cierre. El saldo de la cuenta 1312 debe ser igual a la suma del capital de las cuotas en estado vencida. Las cuotas canceladas no tienen saldo contable.

## Página 3 — Estados de una cuota

Una cuota puede estar en tres estados:

- **Vigente:** todavía no venció, o venció hace menos de un día y el proceso nocturno aún no la pasó a vencida.
- **Vencida:** pasó la fecha de vencimiento y no fue cobrada. El pase a vencido lo realiza el proceso nocturno de la madrugada siguiente al vencimiento.
- **Cancelada:** fue cobrada en su totalidad.

Transiciones permitidas: vigente → vencida (pase a vencido), vigente → cancelada (cobro de cuota vigente), vencida → cancelada (cobro de cuota vencida) y cancelada → vigente o cancelada → vencida (reversa de un cobro). Cada transición queda registrada en el historial de estados del core con fecha y hora.

## Página 4 — Imputación de eventos

Cada evento del core genera un asiento automático. La imputación correcta es:

| Evento | Descripción | Debe | Haber |
|---|---|---|---|
| DESEMBOLSO | Acreditación del préstamo al cliente | 1311 | 1110 |
| PASE_VENCIDO | La cuota vigente pasa a vencida | 1312 | 1311 |
| COBRO_VIGENTE | Cobro de una cuota vigente | 1110 | 1311 |
| COBRO_VENCIDO | Cobro de una cuota vencida | 1110 | **1312** |
| REVERSA_COBRO | Anulación de un cobro (por ejemplo, rechazo del débito) | Cuenta del estado al que vuelve la cuota (1311 si vuelve a vigente, 1312 si vuelve a vencida) | 1110 |

Importante: el cobro de una cuota vencida **siempre** se imputa al haber de la cuenta 1312, porque cancela capital vencido. Imputarlo a la cuenta 1311 deja la 1311 con saldo menor al inventario y la 1312 con saldo mayor, por el mismo importe.

El importe del asiento es el capital de la cuota afectada por el evento.

## Página 5 — Fecha contable y hora de corte

El mayor cierra el día contable a las **23:30**. Las operaciones registradas en el core después de las 23:30 se contabilizan con la fecha contable del día hábil siguiente.

La foto del core para el cierre se toma a las **23:59**. Por lo tanto, una operación registrada entre las 23:30 y las 23:59 del día de cierre ya está reflejada en el inventario del core, pero todavía no en el mayor.

Tratamiento: las diferencias originadas por operaciones entre la hora de corte del mayor y la hora de la foto del core **no requieren asiento de ajuste**. Se regularizan solas al día siguiente, cuando se contabiliza la operación. El analista debe documentarlas en el informe de cierre como diferencia temporal.

Reversas: la reversa de una operación se contabiliza **con la fecha contable de la operación de reversa**, siguiendo la misma regla de hora de corte. Una reversa contabilizada en un período distinto del que corresponde genera una diferencia en el cierre y requiere un asiento de ajuste en el período correcto, además de la anulación del asiento mal fechado.

## Página 6 — Duplicados y reversas de asientos

Un asiento automático duplicado es aquel que se genera dos veces para la **misma referencia de operación**. Debe reversarse con un asiento de origen "reversa" que anule el duplicado. Mientras no se reverse, el mayor muestra el efecto de la operación dos veces.

No son duplicados: dos asientos con el mismo importe y la misma fecha, pero con referencias de operación distintas. Es habitual que varias cuotas del mismo importe se cobren el mismo día (por ejemplo, préstamos de igual monto otorgados el mismo día). Antes de proponer la reversa de un supuesto duplicado, el analista debe verificar que la referencia de operación sea la misma.

Ajuste por duplicado: asiento inverso al duplicado, por el mismo importe y con la misma referencia, con origen "reversa".

## Página 7 — Asientos manuales

Los asientos manuales se registran desde la consola contable por usuarios autorizados. Deben llevar en el campo de referencia el número de operación del core que les da origen. Un asiento manual sin referencia, o con una referencia que no existe en el core, no se considera necesariamente un error: puede corresponder a una regularización autorizada.

Tratamiento: el analista no propone ajustes sobre asientos manuales. Los informa con usuario, fecha, cuentas e importe, y los deriva al responsable contable para su revisión.

## Página 8 — Operaciones no contabilizadas

Una operación del core sin asiento en el mayor indica una falla de la interfaz contable. El control se realiza buscando, para cada operación del período, un asiento con la misma referencia.

Ajuste: asiento con la imputación que corresponde al evento según la página 4, por el capital de la cuota, con la referencia de la operación y la fecha contable del día de la operación.

## Página 9 — Parametría contable

La parametría contable es la tabla del sistema que indica, para cada producto y evento, las cuentas del debe y del haber. Toda modificación de la parametría requiere la aprobación de Contabilidad y debe coincidir con la página 4 de este manual.

Si la parametría difiere del manual, todos los asientos generados con esa configuración están mal imputados. El ajuste es una reclasificación entre las cuentas afectadas por el total de las operaciones mal imputadas, y Sistemas debe corregir la parametría para que no se repita.

## Página 10 — Controles diarios y glosario

Controles diarios del área de Conciliaciones:
1. Saldo de cada cuenta conciliable del mayor contra el inventario del core.
2. Cambios de estado entre la hora de corte del mayor y la hora de la foto del core.
3. Referencias de operación con más de un asiento automático sin reversa.
4. Operaciones del core sin asiento.
5. Asientos manuales sin referencia válida.

Glosario:
- **Core:** sistema transaccional que administra préstamos y cuotas.
- **Mayor:** registro contable de todos los asientos.
- **Inventario:** saldo de capital por estado según el core.
- **Referencia de operación:** identificador único de la operación en el core, que viaja al asiento.
- **Residuo no explicado:** parte de una diferencia sin causa identificada con evidencia. Se informa como tal y no se ajusta hasta tener una causa.
