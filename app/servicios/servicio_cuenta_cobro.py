"""HU-04: Generación de cuentas de cobro.

Por ahora tiene el método de apoyo de la RTF3 (Figura 8): cuánto se cobra por una
vinculación en un periodo. El análisis de caminos está en docs/pruebas/HU-04.md.
"""
from decimal import ROUND_HALF_UP, Decimal

from app.dominio.entidades import FormaPago, Vinculacion
from app.dominio.periodo import limites_del_mes

DIAS_DEL_MES = 30   # el mes se cuenta de 30 días, como en las cuentas de cobro de Critertec
PESO = Decimal("1")


def dias_cobrados(vinculacion: Vinculacion, periodo: str) -> int:
    """Días que se cobran en el mes (RN-07).

    El día 31 cuenta como 30, y terminar el último día del mes (30, 31, 28 o 29)
    cuenta como día 30.
    """
    primer_dia, ultimo_dia = limites_del_mes(periodo)
    inicio = min(max(vinculacion.fecha_inicio, primer_dia).day, DIAS_DEL_MES)
    termina_antes = vinculacion.fecha_fin < ultimo_dia
    fin = min(vinculacion.fecha_fin.day, DIAS_DEL_MES) if termina_antes else DIAS_DEL_MES
    return fin - inicio + 1


def valor_del_periodo(vinculacion: Vinculacion, periodo: str) -> Decimal:
    """Valor de la cuenta de cobro del periodo, en pesos sin centavos (RN-06)."""
    if vinculacion.forma_pago == FormaPago.HONORARIO_MENSUAL:           # nodo 2
        base = vinculacion.valor_mensual                                # nodo 3
    else:
        base = vinculacion.valor_total / vinculacion.numero_meses       # nodo 4

    dias = dias_cobrados(vinculacion, periodo)
    if dias < DIAS_DEL_MES:                                             # nodo 5
        proporcional = base / DIAS_DEL_MES * dias
        return proporcional.quantize(PESO, rounding=ROUND_HALF_UP)      # nodo 6 (V3 y V3b)
    return base.quantize(PESO, rounding=ROUND_HALF_UP)                  # nodo 7 (V1 y V2)
