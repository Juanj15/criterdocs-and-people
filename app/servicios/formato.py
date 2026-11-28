"""Cómo se escriben los valores y las fechas en los documentos (contratos y cuentas de cobro)."""
from datetime import date
from decimal import Decimal
from typing import Optional


def pesos(valor: Optional[Decimal]) -> str:
    """3000000 -> 3.000.000"""
    return f"{int(valor or 0):,}".replace(",", ".")


def fecha(dia: date) -> str:
    """2026-11-25 -> 25/11/2026"""
    return dia.strftime("%d/%m/%Y")
