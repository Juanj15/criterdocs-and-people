"""Pruebas de HU-04: valor_del_periodo() y dias_cobrados() (CDP-37, CDP-34).

valor_del_periodo() es el método de apoyo de la RTF3 (Figura 8, V(G) = 3): V1 honorario
mensual y mes completo, V2 valor total dividido y mes completo, V3 entra a mitad de mes
y V3b sale a mitad de mes. El análisis está en docs/pruebas/HU-04.md.
"""
from datetime import date
from decimal import Decimal

import pytest

from app.dominio.entidades import CuentaCobro, EstadoCuenta, FormaPago, Vinculacion
from app.dominio.periodo import fecha_de_corte, limites_del_mes
from app.servicios.servicio_cuenta_cobro import dias_cobrados, valor_del_periodo


def vinculacion(inicio=date(2026, 8, 1), fin=date(2026, 12, 31), **cambios) -> Vinculacion:
    """Vinculación con honorario mensual de 3.000.000, salvo que se pida otra cosa."""
    datos = {"proyecto": "Conecta Futuro", "cargo": "Docente", "fecha_inicio": inicio,
             "fecha_fin": fin, "forma_pago": FormaPago.HONORARIO_MENSUAL,
             "valor_mensual": Decimal("3000000")}
    return Vinculacion(**{**datos, **cambios})


VALOR_TOTAL = {"forma_pago": FormaPago.VALOR_TOTAL_DIVIDIDO, "valor_mensual": None,
               "valor_total": Decimal("18000000"), "numero_meses": 6}


@pytest.mark.parametrize("vinculacion_del_caso, esperado", [
    pytest.param(vinculacion(), "3000000", id="V1-honorario-mensual-mes-completo"),
    pytest.param(vinculacion(**VALOR_TOTAL), "3000000", id="V2-valor-total-mes-completo"),
    pytest.param(vinculacion(inicio=date(2026, 10, 16)), "1500000", id="V3-inicia-el-16"),
    pytest.param(vinculacion(fin=date(2026, 10, 10)), "1000000", id="V3b-termina-el-10"),
])
def test_v1_a_v3b_valor_del_periodo(vinculacion_del_caso, esperado):
    assert valor_del_periodo(vinculacion_del_caso, "2026-10") == Decimal(esperado)


@pytest.mark.parametrize("inicio, fin, periodo, dias, valor", [
    pytest.param(date(2026, 11, 16), date(2027, 4, 30), "2026-11", 15, "1500000",
                 id="inicia-el-16"),
    pytest.param(date(2026, 8, 1), date(2026, 11, 10), "2026-11", 10, "1000000",
                 id="termina-el-10"),
    pytest.param(date(2026, 8, 1), date(2026, 11, 1), "2026-11", 1, "100000",
                 id="CP-46-termina-el-1"),
    pytest.param(date(2027, 2, 15), date(2027, 6, 30), "2027-02", 16, "1600000",
                 id="inicia-el-15-de-febrero"),
    pytest.param(date(2026, 10, 31), date(2027, 4, 30), "2026-10", 1, "100000",
                 id="inicia-el-31-cuenta-como-30"),
    pytest.param(date(2027, 2, 15), date(2027, 2, 28), "2027-02", 16, "1600000",
                 id="inicia-el-15-y-termina-el-28-de-febrero"),
    pytest.param(date(2028, 2, 15), date(2028, 2, 29), "2028-02", 16, "1600000",
                 id="termina-el-29-de-febrero-bisiesto"),
    pytest.param(date(2026, 8, 1), date(2026, 10, 30), "2026-10", 30, "3000000",
                 id="termina-el-30-en-mes-de-31"),
    pytest.param(date(2026, 8, 1), date(2026, 10, 31), "2026-10", 30, "3000000",
                 id="termina-el-31-ultimo-dia"),
    pytest.param(date(2027, 2, 1), date(2027, 2, 28), "2027-02", 30, "3000000",
                 id="febrero-completo"),
    pytest.param(date(2027, 2, 1), date(2027, 2, 27), "2027-02", 27, "2700000",
                 id="termina-el-27-de-febrero"),
    pytest.param(date(2026, 11, 10), date(2026, 11, 20), "2026-11", 11, "1100000",
                 id="inicia-y-termina-dentro-del-mes"),
])
def test_rn07_dias_cobrados_y_valor_proporcional(inicio, fin, periodo, dias, valor):
    del_caso = vinculacion(inicio=inicio, fin=fin)

    assert dias_cobrados(del_caso, periodo) == dias
    assert valor_del_periodo(del_caso, periodo) == Decimal(valor)


def test_rn06_el_proporcional_se_redondea_al_peso_hacia_arriba_en_la_mitad():
    """15 / 30 × 1 día = 0,5: con ROUND_HALF_UP queda en 1 (el redondeo bancario daría 0)."""
    de_un_dia = vinculacion(fin=date(2026, 11, 1), valor_mensual=Decimal("15"))

    assert valor_del_periodo(de_un_dia, "2026-11") == Decimal("1")


def test_rn06_valor_total_que_no_divide_exacto_queda_en_pesos():
    del_caso = vinculacion(**{**VALOR_TOTAL, "valor_total": Decimal("10000000"),
                              "numero_meses": 3})

    assert valor_del_periodo(del_caso, "2026-10") == Decimal("3333333")


def test_el_valor_no_tiene_centavos():
    valor = valor_del_periodo(vinculacion(inicio=date(2026, 10, 16)), "2026-10")

    assert valor == valor.to_integral_value()
    assert str(valor) == "1500000"


def test_limites_del_mes_y_fecha_de_corte():
    assert limites_del_mes("2026-11") == (date(2026, 11, 1), date(2026, 11, 30))
    assert limites_del_mes("2028-02") == (date(2028, 2, 1), date(2028, 2, 29))
    assert limites_del_mes("2026-12") == (date(2026, 12, 1), date(2026, 12, 31))
    assert fecha_de_corte("2026-11") == date(2026, 11, 25)


def test_rn08_toda_cuenta_nueva_queda_en_estado_generada():
    cuenta = CuentaCobro(id_colaborador=1, id_vinculacion=1, consecutivo=7, periodo="2026-11",
                         proyecto="Conecta Futuro", dias=30, valor=Decimal("3000000"),
                         pdf=b"%PDF", fecha_generacion=date(2026, 11, 25))

    assert cuenta.estado == EstadoCuenta.GENERADA
    assert cuenta.id_cuenta is None
    assert cuenta.nombre_archivo == "cuenta_cobro_007_2026-11.pdf"


def test_rn08_el_estado_de_la_cuenta_tiene_los_cuatro_estados_de_la_rtf4():
    assert [estado.value for estado in EstadoCuenta] == [
        "GENERADA", "DEVUELTA", "APROBADA", "PAGADA"]
