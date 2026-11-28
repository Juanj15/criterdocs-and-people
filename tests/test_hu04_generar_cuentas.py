"""Pruebas de HU-04: ServicioCuentaCobro (CDP-31, CDP-32, CDP-33, CDP-35).

Cada prueba lleva el camino del grafo de flujo de la RTF3 (Figura 7, V(G) = 7) que está
en docs/pruebas/HU-04.md: C1 periodo ya procesado, C2 sin vinculaciones, C3 colaborador
inactivo, C4 vinculación no vigente o sin contrato, C5 falla una cuenta (except), C6 una
cuenta generada y C7 varias vueltas. G1 y G2 son los caminos de generar_corte().
"""
import time
from datetime import date
from decimal import Decimal
from unittest.mock import Mock, patch

import pytest

from app.dominio.entidades import CuentaCobro, EstadoCuenta
from app.persistencia.repositorio_colaborador import ErrorPersistencia
from app.persistencia.repositorio_contrato import RepositorioContratoMemoria
from app.persistencia.repositorio_cuenta_cobro import RepositorioCuentaCobroMemoria
from app.servicios.generador_pdf import ErrorGeneracionPDF, GeneradorPDF
from app.servicios.servicio_cuenta_cobro import ServicioCuentaCobro
from tests.apoyo_cuentas import NOVIEMBRE, PDF, Escenario, proyecto, proyecto_valor_total


@pytest.fixture
def contratos():
    return RepositorioContratoMemoria()


@pytest.fixture
def cuentas():
    return RepositorioCuentaCobroMemoria()


@pytest.fixture
def escenario(repositorio, contratos, cuentas):
    return Escenario(repositorio, contratos, cuentas)


@pytest.fixture
def servicio_cuentas(repositorio, contratos, cuentas):
    return ServicioCuentaCobro(repositorio, contratos, cuentas)


def generador_que_falla_en(*posiciones):
    """Generador simulado: falla en las llamadas indicadas (la primera es la 1)."""
    generador = Mock(spec=GeneradorPDF)
    generador.generar.side_effect = [
        ErrorGeneracionPDF("se cayó el servicio de PDF") if numero in posiciones else PDF
        for numero in range(1, max(posiciones) + 5)]
    return generador


# ---------- caminos de generar_cuentas_del_periodo() ----------

def test_c1_el_periodo_ya_fue_procesado(servicio_cuentas, escenario, cuentas):
    escenario.colaborador("Laura Gómez", "1037654321")
    servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.codigo == "PERIODO_YA_PROCESADO"
    assert resultado.mensaje == "El periodo 2026-11 ya fue procesado"
    assert len(cuentas.del_periodo(NOVIEMBRE)) == 1


def test_c2_no_hay_ninguna_vinculacion(servicio_cuentas, cuentas):
    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.exito is False
    assert resultado.codigo == "SIN_VINCULACIONES_HABILITADAS"
    assert resultado.mensaje == "No hay vinculaciones habilitadas para el periodo"
    assert cuentas.del_periodo(NOVIEMBRE) == []


def test_c3_el_colaborador_esta_inactivo(servicio_cuentas, escenario, cuentas):
    escenario.colaborador("Andrés Ruiz", "71000111", activo=False)

    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.codigo == "SIN_VINCULACIONES_HABILITADAS"
    assert cuentas.del_periodo(NOVIEMBRE) == []


def test_c4_la_vinculacion_termino_el_mes_anterior(servicio_cuentas, escenario):
    escenario.colaborador("Laura Gómez", "1037654321", proyecto(fin=date(2026, 10, 31)))

    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.codigo == "SIN_VINCULACIONES_HABILITADAS"


def test_c4_la_vinculacion_empieza_el_mes_siguiente(servicio_cuentas, escenario):
    escenario.colaborador("Laura Gómez", "1037654321", proyecto(inicio=date(2026, 12, 1)))

    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.codigo == "SIN_VINCULACIONES_HABILITADAS"


def test_c4_la_vinculacion_vigente_no_tiene_contrato(servicio_cuentas, escenario):
    """Segunda parte de la condición compuesta del nodo 7 (CP-55): sin contrato no hay cobro."""
    escenario.colaborador("Sofía Restrepo", "43000222", con_contrato=False)

    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.codigo == "SIN_VINCULACIONES_HABILITADAS"


def test_c4_limite_si_termina_el_primer_dia_del_mes_si_esta_vigente(servicio_cuentas, escenario):
    escenario.colaborador("Laura Gómez", "1037654321", proyecto(fin=date(2026, 11, 1)))

    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.codigo == "CORTE_PROCESADO"
    assert (resultado.datos.generadas[0].dias, resultado.datos.generadas[0].valor) == (
        1, Decimal("100000"))


def test_c4_limite_si_empieza_el_ultimo_dia_del_mes_si_esta_vigente(servicio_cuentas, escenario):
    escenario.colaborador("Laura Gómez", "1037654321", proyecto(inicio=date(2026, 11, 30)))

    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.datos.generadas[0].dias == 1


def test_c5_falla_el_pdf_de_la_unica_cuenta(repositorio, contratos, cuentas, escenario, caplog):
    escenario.colaborador("Laura Gómez", "1037654321", historicas=6)
    servicio = ServicioCuentaCobro(repositorio, contratos, cuentas, generador_que_falla_en(1))

    resultado = servicio.generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.codigo == "CORTE_PROCESADO"
    assert resultado.mensaje == "0 cuentas generadas y 1 con error"
    assert resultado.datos.generadas == []
    assert [(e.colaborador, e.proyecto, e.motivo) for e in resultado.datos.errores] == [
        ("Laura Gómez", "Conecta Futuro", "No se pudo generar el PDF de la cuenta")]
    assert cuentas.del_periodo(NOVIEMBRE) == []
    assert "se cayó el servicio de PDF" in caplog.text


def test_c5_el_consecutivo_no_se_gasta_si_la_cuenta_falla(repositorio, contratos, cuentas,
                                                          escenario):
    escenario.colaborador("Laura Gómez", "1037654321", historicas=6)
    ServicioCuentaCobro(repositorio, contratos, cuentas,
                        generador_que_falla_en(1)).generar_cuentas_del_periodo(NOVIEMBRE)

    resultado = ServicioCuentaCobro(repositorio, contratos,
                                    cuentas).generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.datos.generadas[0].consecutivo == 7


def test_c5_falla_el_guardado_de_la_cuenta(servicio_cuentas, escenario, cuentas):
    escenario.colaborador("Laura Gómez", "1037654321")

    with patch.object(cuentas, "guardar", side_effect=ErrorPersistencia("sin conexión")):
        resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.mensaje == "0 cuentas generadas y 1 con error"
    assert resultado.datos.errores[0].motivo == "No se pudo guardar la cuenta"
    assert cuentas.del_periodo(NOVIEMBRE) == []


def test_c6_una_cuenta_generada_con_el_siguiente_consecutivo(servicio_cuentas, escenario,
                                                             cuentas):
    laura = escenario.colaborador("Laura Gómez", "1037654321", historicas=6)

    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    cuenta = resultado.datos.generadas[0]
    assert resultado.exito is True
    assert resultado.codigo == "CORTE_PROCESADO"
    assert resultado.mensaje == "1 cuenta generada"
    assert resultado.datos.mensaje == "1 cuenta generada"
    assert resultado.datos.periodo == NOVIEMBRE
    assert resultado.datos.errores == []
    assert (cuenta.consecutivo, cuenta.estado) == (7, EstadoCuenta.GENERADA)
    assert (cuenta.dias, cuenta.valor, cuenta.proyecto) == (
        30, Decimal("3000000"), "Conecta Futuro")
    assert cuenta.id_vinculacion == laura.vinculaciones[0].id_vinculacion
    assert cuenta.fecha_generacion == date.today()
    assert cuentas.del_periodo(NOVIEMBRE) == [cuenta]
    assert resultado.datos.colaboradores == {laura.id_colaborador: "Laura Gómez"}


def test_c7_dos_proyectos_un_inactivo_y_una_vencida(servicio_cuentas, escenario):
    laura = escenario.colaborador("Laura Gómez", "1037654321", proyecto(),
                                  proyecto("Soy Digital"), historicas=6)
    escenario.colaborador("Andrés Ruiz", "71000111", activo=False)
    escenario.colaborador("Marta Díaz", "32000333", proyecto(fin=date(2026, 10, 31)))

    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    generadas = resultado.datos.generadas
    assert resultado.mensaje == "2 cuentas generadas"
    assert [(c.id_colaborador, c.proyecto, c.consecutivo) for c in generadas] == [
        (laura.id_colaborador, "Conecta Futuro", 7), (laura.id_colaborador, "Soy Digital", 8)]


# ---------- pruebas del ciclo (nodo 5) ----------

def test_bucle_cero_vueltas(servicio_cuentas, cuentas):
    resultado = servicio_cuentas.generar_cuentas_del_periodo("2027-07")

    assert resultado.codigo == "SIN_VINCULACIONES_HABILITADAS"
    assert cuentas.del_periodo("2027-07") == []


def test_bucle_una_vuelta_toma_el_siguiente_consecutivo(servicio_cuentas, escenario):
    escenario.colaborador("Sofía Restrepo", "43000222")

    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    assert [c.consecutivo for c in resultado.datos.generadas] == [1]


def test_bucle_dos_vueltas_del_mismo_colaborador(servicio_cuentas, escenario):
    escenario.colaborador("Laura Gómez", "1037654321", proyecto(), proyecto("Soy Digital"),
                          historicas=6)

    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    assert [c.consecutivo for c in resultado.datos.generadas] == [7, 8]


def test_bucle_dos_vueltas_de_colaboradores_distintos(servicio_cuentas, escenario):
    laura = escenario.colaborador("Laura Gómez", "1037654321", historicas=6)
    carlos = escenario.colaborador("Carlos Pérez", "98000444", proyecto_valor_total(),
                                   historicas=2)

    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    assert {c.id_colaborador: c.consecutivo for c in resultado.datos.generadas} == {
        laura.id_colaborador: 7, carlos.id_colaborador: 3}
    assert resultado.datos.generadas[1].valor == Decimal("3000000")


def test_bucle_cincuenta_vinculaciones_en_menos_de_tres_segundos(servicio_cuentas, escenario,
                                                                 cuentas):
    """RNF-01 y RNF-07: 50 vinculaciones habilitadas, con su PDF, en menos de 3 s."""
    for numero in range(50):
        escenario.colaborador(f"Colaborador {numero}", f"8000{numero:04d}")

    inicio = time.perf_counter()
    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)
    duracion = time.perf_counter() - inicio

    assert resultado.mensaje == "50 cuentas generadas"
    assert len(cuentas.del_periodo(NOVIEMBRE)) == 50
    assert all(c.pdf.startswith(b"%PDF") for c in resultado.datos.generadas)
    assert duracion < 3


def test_bucle_error_en_medio_falla_la_segunda_de_tres(repositorio, contratos, cuentas,
                                                       escenario):
    """CP-52: falla la de Carlos; Laura queda con la 7 y Sofía con la 1, sin saltos."""
    escenario.colaborador("Laura Gómez", "1037654321", historicas=6)
    carlos = escenario.colaborador("Carlos Pérez", "98000444", proyecto_valor_total(),
                                   historicas=2)
    escenario.colaborador("Sofía Restrepo", "43000222", proyecto("Soy Digital"))
    servicio = ServicioCuentaCobro(repositorio, contratos, cuentas, generador_que_falla_en(2))

    resultado = servicio.generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.mensaje == "2 cuentas generadas y 1 con error"
    assert [c.consecutivo for c in resultado.datos.generadas] == [7, 1]
    assert [(e.colaborador, e.proyecto) for e in resultado.datos.errores] == [
        ("Carlos Pérez", "Talento Tec")]
    assert [c.consecutivo for c in cuentas.del_colaborador(carlos.id_colaborador)] == [1, 2]


# ---------- caminos de generar_corte() ----------

def test_g1_solo_el_auxiliar_puede_generar_el_corte(servicio_cuentas, escenario, cuentas,
                                                    direccion):
    escenario.colaborador("Laura Gómez", "1037654321")

    assert servicio_cuentas.generar_corte(NOVIEMBRE, direccion).codigo == "ACCESO_NO_AUTORIZADO"
    assert servicio_cuentas.generar_corte(NOVIEMBRE, None).codigo == "ACCESO_NO_AUTORIZADO"
    assert cuentas.del_periodo(NOVIEMBRE) == []


def test_g2_el_auxiliar_genera_el_corte(servicio_cuentas, escenario, auxiliar):
    escenario.colaborador("Laura Gómez", "1037654321")

    resultado = servicio_cuentas.generar_corte(NOVIEMBRE, auxiliar)

    assert resultado.codigo == "CORTE_PROCESADO"
    assert resultado.mensaje == "1 cuenta generada"


# ---------- resumen, PDF y consultas ----------

def test_mensaje_con_varias_generadas_y_varios_errores(repositorio, contratos, cuentas,
                                                       escenario):
    for numero in range(5):
        escenario.colaborador(f"Colaborador {numero}", f"8000{numero:04d}")
    servicio = ServicioCuentaCobro(repositorio, contratos, cuentas,
                                   generador_que_falla_en(2, 4))

    resultado = servicio.generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.mensaje == "3 cuentas generadas y 2 con error"


def test_el_pdf_de_la_cuenta_lleva_los_datos_de_la_especificacion(servicio_cuentas, escenario):
    escenario.colaborador("Laura Gómez", "1037654321", historicas=6)

    pdf = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE).datos.generadas[0].pdf

    assert pdf.startswith(b"%PDF")
    for texto in ("CUENTA DE COBRO N.\xb0 7", "Medell\xedn", "CRITERTEC debe a Laura G\xf3mez",
                  "C.C. 1037654321", "$3.000.000", "30 d\xedas", "Docente", "Conecta Futuro",
                  "2026-11", "25/11/2026", "PS-2026-0001", "Honorario mensual", "Bancolombia",
                  "12345678901", "Firma del contratista"):
        assert texto.encode("latin-1") in pdf, texto


def test_el_pdf_de_un_proyecto_de_valor_total_y_dias_proporcionales(servicio_cuentas, escenario):
    escenario.colaborador("Carlos Pérez", "98000444",
                          proyecto_valor_total(inicio=date(2026, 11, 16)))

    cuenta = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE).datos.generadas[0]

    assert (cuenta.dias, cuenta.valor) == (15, Decimal("1500000"))
    assert b"$1.500.000" in cuenta.pdf and b"15 d\xedas" in cuenta.pdf
    assert b"Valor total dividido" in cuenta.pdf


def test_consultar_las_cuentas_del_periodo(servicio_cuentas, escenario, auxiliar, direccion):
    laura = escenario.colaborador("Laura Gómez", "1037654321", historicas=6)
    servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    resultado = servicio_cuentas.consultar_periodo(NOVIEMBRE, direccion)
    vacio = servicio_cuentas.consultar_periodo("2027-07", auxiliar)

    assert resultado.codigo == "CUENTAS_DEL_PERIODO"
    assert [c.consecutivo for c in resultado.datos.generadas] == [7]
    assert resultado.datos.colaboradores[laura.id_colaborador] == "Laura Gómez"
    assert vacio.datos.generadas == []
    assert servicio_cuentas.consultar_periodo(NOVIEMBRE, None).codigo == "ACCESO_NO_AUTORIZADO"


def test_consultar_las_cuentas_de_un_colaborador(servicio_cuentas, escenario, auxiliar,
                                                 direccion):
    laura = escenario.colaborador("Laura Gómez", "1037654321", historicas=6)
    servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    resultado = servicio_cuentas.del_colaborador(laura.id_colaborador, direccion)

    assert resultado.codigo == "CUENTAS_DEL_COLABORADOR"
    assert [c.consecutivo for c in resultado.datos.generadas] == [1, 2, 3, 4, 5, 6, 7]
    assert servicio_cuentas.del_colaborador(999, auxiliar).codigo == "COLABORADOR_NO_ENCONTRADO"
    assert servicio_cuentas.del_colaborador(1, None).codigo == "ACCESO_NO_AUTORIZADO"


def test_descargar_una_cuenta(servicio_cuentas, escenario, auxiliar, direccion):
    escenario.colaborador("Laura Gómez", "1037654321", historicas=6)
    cuenta = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE).datos.generadas[0]

    resultado = servicio_cuentas.descargar(cuenta.id_cuenta, direccion)

    assert resultado.codigo == "CUENTA_ENCONTRADA"
    assert resultado.datos.nombre_archivo == "cuenta_cobro_007_2026-11.pdf"
    assert servicio_cuentas.descargar(999, auxiliar).codigo == "CUENTA_NO_ENCONTRADA"
    assert servicio_cuentas.descargar(cuenta.id_cuenta, None).codigo == "ACCESO_NO_AUTORIZADO"


# ---------- repositorio en memoria ----------

def _cuenta(consecutivo=1, periodo=NOVIEMBRE, id_colaborador=1, id_vinculacion=1) -> CuentaCobro:
    return CuentaCobro(id_colaborador=id_colaborador, id_vinculacion=id_vinculacion,
                       consecutivo=consecutivo, periodo=periodo, proyecto="Conecta Futuro",
                       dias=30, valor=Decimal("3000000"), pdf=PDF,
                       fecha_generacion=date(2026, 11, 25))


def test_repositorio_guarda_asigna_id_y_devuelve_copias(cuentas):
    guardada = cuentas.guardar(_cuenta())
    guardada.valor = Decimal("1")

    assert guardada.id_cuenta == 1
    assert cuentas.buscar_por_id(1).valor == Decimal("3000000")
    assert cuentas.buscar_por_id(999) is None


def test_repositorio_periodo_procesado_y_ultimos_consecutivos(cuentas):
    cuentas.guardar(_cuenta(1, "2026-10"))
    cuentas.guardar(_cuenta(2, NOVIEMBRE))
    cuentas.guardar(_cuenta(1, NOVIEMBRE, id_colaborador=2, id_vinculacion=5))

    assert cuentas.periodo_procesado(NOVIEMBRE) is True
    assert cuentas.periodo_procesado("2026-12") is False
    assert cuentas.ultimos_consecutivos() == {1: 2, 2: 1}
    assert [c.id_colaborador for c in cuentas.del_periodo(NOVIEMBRE)] == [1, 2]
    assert [c.consecutivo for c in cuentas.del_colaborador(1)] == [1, 2]


def test_repositorio_no_repite_el_consecutivo_de_un_colaborador(cuentas):
    cuentas.guardar(_cuenta(7, "2026-10"))

    with pytest.raises(ErrorPersistencia, match="consecutivo"):
        cuentas.guardar(_cuenta(7, NOVIEMBRE))


def test_repositorio_una_sola_cuenta_por_vinculacion_y_periodo(cuentas):
    cuentas.guardar(_cuenta(7))

    with pytest.raises(ErrorPersistencia, match="periodo"):
        cuentas.guardar(_cuenta(8))


def test_el_listado_del_corte_trae_cada_vinculacion_con_su_colaborador(repositorio, contratos,
                                                                       escenario):
    laura = escenario.colaborador("Laura Gómez", "1037654321", proyecto(),
                                  proyecto("Soy Digital"))
    escenario.colaborador("Sofía Restrepo", "43000222", con_contrato=False)

    pares = repositorio.vinculaciones_con_colaborador()

    assert [(c.nombre_completo, v.proyecto) for c, v in pares] == [
        ("Laura Gómez", "Conecta Futuro"), ("Laura Gómez", "Soy Digital"),
        ("Sofía Restrepo", "Conecta Futuro")]
    assert contratos.numeros_por_vinculacion() == {
        v.id_vinculacion: f"PS-2026-{v.id_vinculacion:04d}" for v in laura.vinculaciones}
