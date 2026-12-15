"""Imputación contable correcta según el manual (página 4). Única fuente en el código.

La usan el generador de escenarios (parametría correcta de la cartera base) y la verificación
de evidencia (¿la parametría configurada difiere del manual?).
"""

# (evento, estado de la cuota) -> (cuenta del debe, cuenta del haber)
IMPUTACION_MANUAL = {
    ("DESEMBOLSO", "vigente"): ("1311", "1110"),
    ("PASE_VENCIDO", "vigente"): ("1312", "1311"),
    ("COBRO_VIGENTE", "vigente"): ("1110", "1311"),
    ("COBRO_VENCIDO", "vencida"): ("1110", "1312"),
    ("REVERSA_COBRO", "vigente"): ("1311", "1110"),
    ("REVERSA_COBRO", "vencida"): ("1312", "1110"),
}
