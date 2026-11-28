"""Cuentas de cobro en PostgreSQL: repositorio, restricciones y corte por la API (CDP-32).

Usa el mismo Escenario de las pruebas unitarias, con los repositorios SQL.
"""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import event

from app.dominio.entidades import CuentaCobro, EstadoCuenta
from app.persistencia.repositorio_colaborador import ErrorPersistencia
from app.persistencia.sql.repositorio_cuenta_cobro import RepositorioCuentaCobroSQL
from app.servicios.servicio_cuenta_cobro import ServicioCuentaCobro
from tests.apoyo_cuentas import NOVIEMBRE, PDF, Escenario, proyecto, proyecto_valor_total

pytestmark = pytest.mark.integracion

ADMIN = {"X-Rol": "ADMINISTRATIVO"}


@pytest.fixture
def repo_cuentas(sesiones):
    return RepositorioCuentaCobroSQL(sesiones)


@pytest.fixture
def escenario(repo_colaboradores, repo_contratos, repo_cuentas):
    return Escenario(repo_colaboradores, repo_contratos, repo_cuentas)


@pytest.fixture
def servicio_cuentas(repo_colaboradores, repo_contratos, repo_cuentas):
    return ServicioCuentaCobro(repo_colaboradores, repo_contratos, repo_cuentas)


def cuenta_de(colaborador, consecutivo, periodo=NOVIEMBRE, indice=0) -> CuentaCobro:
    """Cuenta sin guardar para uno de los proyectos del colaborador."""
    vinculacion = colaborador.vinculaciones[indice]
    return CuentaCobro(id_colaborador=colaborador.id_colaborador,
                       id_vinculacion=vinculacion.id_vinculacion, consecutivo=consecutivo,
                       periodo=periodo, proyecto=vinculacion.proyecto, dias=15,
                       valor=Decimal("1500000"), pdf=b"%PDF cuenta \x00\xff",
                       fecha_generacion=date(2026, 11, 25))


def test_la_migracion_crea_la_tabla_de_cuentas_con_valor_numeric_14_2(motor):
    with motor.connect() as conexion:
        fila = conexion.exec_driver_sql(
            "SELECT numeric_precision, numeric_scale FROM information_schema.columns "
            "WHERE table_name = 'cuenta_cobro' AND column_name = 'valor'").one()

    assert tuple(fila) == (14, 2)


def test_guardar_y_leer_una_cuenta_con_su_pdf(repo_cuentas, escenario):
    laura = escenario.colaborador("Laura Gómez", "1037654321")

    guardada = repo_cuentas.guardar(cuenta_de(laura, 7))
    leida = repo_cuentas.buscar_por_id(guardada.id_cuenta)

    assert guardada.id_cuenta == 1
    assert leida == guardada
    assert leida.pdf == b"%PDF cuenta \x00\xff"
    assert (leida.consecutivo, leida.periodo, leida.dias) == (7, NOVIEMBRE, 15)
    assert leida.valor == Decimal("1500000.00")
    assert leida.estado == EstadoCuenta.GENERADA
    assert leida.fecha_generacion == date(2026, 11, 25)
    assert repo_cuentas.buscar_por_id(999) is None


def test_periodo_procesado_consecutivos_y_listados(repo_cuentas, escenario):
    laura = escenario.colaborador("Laura Gómez", "1037654321", proyecto(),
                                  proyecto("Soy Digital"), historicas=6)
    carlos = escenario.colaborador("Carlos Pérez", "98000444", historicas=2)
    repo_cuentas.guardar(cuenta_de(laura, 8, indice=1))
    repo_cuentas.guardar(cuenta_de(laura, 7))
    repo_cuentas.guardar(cuenta_de(carlos, 3))

    assert repo_cuentas.periodo_procesado(NOVIEMBRE) is True
    assert repo_cuentas.periodo_procesado("2026-12") is False
    assert repo_cuentas.ultimos_consecutivos() == {laura.id_colaborador: 8,
                                                   carlos.id_colaborador: 3}
    assert [(c.id_colaborador, c.consecutivo) for c in repo_cuentas.del_periodo(NOVIEMBRE)] == [
        (laura.id_colaborador, 8), (laura.id_colaborador, 7), (carlos.id_colaborador, 3)]
    assert [c.consecutivo for c in repo_cuentas.del_colaborador(laura.id_colaborador)] == [
        1, 2, 3, 4, 5, 6, 7, 8]
    assert repo_cuentas.del_colaborador(999) == []


def test_el_consecutivo_no_se_repite_para_el_mismo_colaborador(repo_cuentas, escenario):
    laura = escenario.colaborador("Laura Gómez", "1037654321", proyecto(),
                                  proyecto("Soy Digital"))
    repo_cuentas.guardar(cuenta_de(laura, 7))

    with pytest.raises(ErrorPersistencia):
        repo_cuentas.guardar(cuenta_de(laura, 7, indice=1))

    assert len(repo_cuentas.del_periodo(NOVIEMBRE)) == 1


def test_dos_colaboradores_pueden_tener_el_mismo_consecutivo(repo_cuentas, escenario):
    laura = escenario.colaborador("Laura Gómez", "1037654321")
    carlos = escenario.colaborador("Carlos Pérez", "98000444")

    repo_cuentas.guardar(cuenta_de(laura, 1))
    repo_cuentas.guardar(cuenta_de(carlos, 1))

    assert len(repo_cuentas.del_periodo(NOVIEMBRE)) == 2


def test_una_sola_cuenta_por_vinculacion_y_periodo(repo_cuentas, escenario):
    laura = escenario.colaborador("Laura Gómez", "1037654321")
    repo_cuentas.guardar(cuenta_de(laura, 7))

    with pytest.raises(ErrorPersistencia):
        repo_cuentas.guardar(cuenta_de(laura, 8))


def test_el_listado_del_corte_no_trae_los_documentos(repo_colaboradores, repo_contratos,
                                                     escenario):
    laura = escenario.colaborador("Laura Gómez", "1037654321", proyecto(),
                                  proyecto("Soy Digital"))
    escenario.colaborador("Sofía Restrepo", "43000222", con_contrato=False)

    pares = repo_colaboradores.vinculaciones_con_colaborador()

    assert [(c.nombre_completo, v.proyecto) for c, v in pares] == [
        ("Laura Gómez", "Conecta Futuro"), ("Laura Gómez", "Soy Digital"),
        ("Sofía Restrepo", "Conecta Futuro")]
    assert pares[0][0].documentos == {}
    assert repo_contratos.numeros_por_vinculacion() == {
        v.id_vinculacion: f"PS-2026-{v.id_vinculacion:04d}" for v in laura.vinculaciones}


def test_el_corte_completo_con_postgresql(servicio_cuentas, escenario, repo_cuentas):
    laura = escenario.colaborador("Laura Gómez", "1037654321", proyecto(),
                                  proyecto("Soy Digital"), historicas=6)
    carlos = escenario.colaborador("Carlos Pérez", "98000444", proyecto_valor_total(),
                                   historicas=2)
    escenario.colaborador("Andrés Ruiz", "71000111", activo=False)
    escenario.colaborador("Sofía Restrepo", "43000222", con_contrato=False)

    resultado = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)
    repetido = servicio_cuentas.generar_cuentas_del_periodo(NOVIEMBRE)

    assert resultado.mensaje == "3 cuentas generadas"
    assert [(c.id_colaborador, c.consecutivo) for c in repo_cuentas.del_periodo(NOVIEMBRE)] == [
        (laura.id_colaborador, 7), (laura.id_colaborador, 8), (carlos.id_colaborador, 3)]
    assert repetido.codigo == "PERIODO_YA_PROCESADO"


def _consultas_del_corte(motor_del_repositorio, servicio, periodo) -> int:
    """Cuenta los SELECT que hace un corte."""
    consultas = []

    def anotar(_conexion, _cursor, sentencia, *_resto):
        if sentencia.lstrip().upper().startswith("SELECT"):
            consultas.append(sentencia)

    event.listen(motor_del_repositorio, "before_cursor_execute", anotar)
    try:
        servicio.generar_cuentas_del_periodo(periodo)
    finally:
        event.remove(motor_del_repositorio, "before_cursor_execute", anotar)
    return len(consultas)


def test_rnf07_el_corte_hace_las_mismas_consultas_con_2_o_con_12_vinculaciones(
        servicio_cuentas, escenario, motor_del_repositorio):
    """Las consultas del corte son fijas: no hay una por vinculación."""
    for numero in range(2):
        escenario.colaborador(f"Colaborador {numero}", f"8000{numero:04d}")
    con_dos = _consultas_del_corte(motor_del_repositorio, servicio_cuentas, "2026-11")
    for numero in range(2, 12):
        escenario.colaborador(f"Colaborador {numero}", f"8000{numero:04d}")
    con_doce = _consultas_del_corte(motor_del_repositorio, servicio_cuentas, "2026-12")

    assert con_dos == con_doce
    assert con_doce <= 6


# ---------- la API con la base real ----------

def test_api_generar_el_corte_consultar_y_descargar(cliente_bd, aplicacion_bd):
    repositorios = aplicacion_bd.state.contenedor.repositorios
    Escenario(repositorios.colaboradores, repositorios.contratos,
              repositorios.cuentas).colaborador("Laura Gómez", "1037654321", historicas=6)

    corte = cliente_bd.post("/cuentas-cobro/cortes", json={"periodo": NOVIEMBRE}, headers=ADMIN)
    repetido = cliente_bd.post("/cuentas-cobro/cortes", json={"periodo": NOVIEMBRE},
                               headers=ADMIN)
    del_periodo = cliente_bd.get("/cuentas-cobro", params={"periodo": NOVIEMBRE}, headers=ADMIN)
    id_cuenta = corte.json()["cuentas"][0]["id_cuenta"]
    descarga = cliente_bd.get(f"/cuentas-cobro/{id_cuenta}/pdf", headers=ADMIN)

    assert corte.status_code == 201 and corte.json()["mensaje"] == "1 cuenta generada"
    assert (corte.json()["cuentas"][0]["consecutivo"], corte.json()["cuentas"][0]["valor"]) == (
        7, 3000000)
    assert repetido.status_code == 409
    assert [c["consecutivo"] for c in del_periodo.json()["cuentas"]] == [7]
    assert descarga.content.startswith(b"%PDF")
    assert PDF != descarga.content
