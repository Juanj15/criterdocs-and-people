"""Periodo de una cuenta de cobro: un mes escrito como `AAAA-MM` (RN-04)."""
import calendar
from datetime import date
from typing import Tuple

PATRON_PERIODO = r"^\d{4}-(0[1-9]|1[0-2])$"
DIA_DE_CORTE = 25


def limites_del_mes(periodo: str) -> Tuple[date, date]:
    """Primer y último día del mes del periodo."""
    anio, mes = (int(parte) for parte in periodo.split("-"))
    return date(anio, mes, 1), date(anio, mes, calendar.monthrange(anio, mes)[1])


def fecha_de_corte(periodo: str) -> date:
    """El corte de las cuentas de cobro es el día 25 del mes."""
    return limites_del_mes(periodo)[0].replace(day=DIA_DE_CORTE)
