"""Formato de salida, validado con Pydantic. Lo usan el workflow y el agente por igual."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator

TipoCausa = Literal[
    "cambio_estado_cierre",
    "duplicado_sin_reversar",
    "no_contabilizada",
    "asiento_manual_sin_correlato",
    "parametria_incorrecta",
    "otra",
]

TOLERANCIA = 0.01


class Causa(BaseModel):
    tipo: TipoCausa
    monto: float = Field(description="Aporte con signo a la diferencia (mayor - core) de la cuenta")
    evidencia: list[str] = Field(min_length=1, description="Ids de asientos, referencias de operación, cuotas, páginas del manual")
    descripcion: str = Field(min_length=5)


class InformeCuenta(BaseModel):
    cuenta: str
    diferencia: float
    causas: list[Causa] = []
    residuo_no_explicado: float = 0.0

    @model_validator(mode="after")
    def cuadra(self):
        explicado = sum(c.monto for c in self.causas)
        if abs(explicado + self.residuo_no_explicado - self.diferencia) > TOLERANCIA:
            raise ValueError(
                f"Cuenta {self.cuenta}: causas ({explicado:.2f}) + residuo "
                f"({self.residuo_no_explicado:.2f}) no suman la diferencia ({self.diferencia:.2f})")
        return self


class InformeCierre(BaseModel):
    cierre_id: int
    modo: Literal["workflow", "hibrido"]
    cuentas: list[InformeCuenta]
    resumen: str = ""
    ajustes_propuestos: list[str] = []
    pasos: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    costo_usd: float = 0.0
    latencia_s: float = 0.0
    incompleto: bool = False
    corte: str | None = None  # qué presupuesto se agotó, si alguno
