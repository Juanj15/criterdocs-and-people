"""Trazabilidad en PostgreSQL: solo inserción, trigger y atomicidad (CDP-65, CDP-66)."""
from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError

from app.dominio.entidades import (Contrato, CuentaCobro, EventoTrazabilidad,
                                   RegistroTrazabilidad, TipoDocumentoGenerado)
from app.persistencia.repositorio_colaborador import ErrorPersistencia
from app.persistencia.sql.repositorio_cuenta_cobro import RepositorioCuentaCobroSQL
from app.persistencia.sql.repositorio_trazabilidad import RepositorioTrazabilidadSQL
from tests.apoyo_cuentas import NOVIEMBRE, Escenario
from tests.integracion.test_api_postgresql import cargar_documentos, registrar

pytestmark = pytest.mark.integracion

ADMIN = {"X-Rol": "ADMINISTRATIVO"}
CONTRATO = TipoDocumentoGenerado.CONTRATO
CUENTA = TipoDocumentoGenerado.CUENTA_COBRO


@pytest.fixture
def repo_trazabilidad(sesiones):
    return RepositorioTrazabilidadSQL(sesiones)


@pytest.fixture
def repo_cuentas(sesiones):
    return RepositorioCuentaCobroSQL(sesiones)


@pytest.fixture
def laura(repo_colaboradores, repo_contratos, repo_cuentas):
    """Laura guardada, sin contrato ni cuentas."""
    return Escenario(repo_colaboradores, repo_contratos, repo_cuentas).colaborador(
        "Laura Gómez", "1037654321", con_contrato=False)


def registro_de(colaborador, evento=EventoTrazabilidad.GENERADO, tipo=CONTRATO,
                **cambios) -> RegistroTrazabilidad:
    """Registro sin guardar del colaborador."""
    datos = {"id_colaborador": colaborador.id_colaborador, "tipo_documento": tipo,
             "numero_documento": "PS-2026-0001", "evento": evento, "usuario": "ADMINISTRATIVO"}
    return RegistroTrazabilidad(**{**datos, **cambios})


def contrato_de(colaborador) -> Contrato:
    vinculacion = colaborador.vinculaciones[0]
    return Contrato(id_colaborador=colaborador.id_colaborador,
                    id_vinculacion=vinculacion.id_vinculacion, numero="PS-2026-0001",
                    proyecto=vinculacion.proyecto, forma_pago=vinculacion.forma_pago,
                    pdf=b"%PDF contrato", fecha_generacion=date(2026, 11, 27))


def cuenta_de(colaborador) -> CuentaCobro:
    vinculacion = colaborador.vinculaciones[0]
    return CuentaCobro(id_colaborador=colaborador.id_colaborador,
                       id_vinculacion=vinculacion.id_vinculacion, consecutivo=7,
                       periodo=NOVIEMBRE, proyecto=vinculacion.proyecto, dias=30,
                       valor=Decimal("3000000"), pdf=b"%PDF cuenta",
                       fecha_generacion=date(2026, 11, 25))


def _filas(motor, tabla: str) -> int:
    with motor.connect() as conexion:
        return conexion.execute(text(f"SELECT count(*) FROM {tabla}")).scalar_one()


def test_la_migracion_crea_la_tabla_de_trazabilidad(motor):
    assert "registro_trazabilidad" in inspect(motor).get_table_names()


def test_registrar_y_leer_un_registro(repo_trazabilidad, laura):
    cuando = datetime(2026, 11, 27, 22, 15, 30)

    guardado = repo_trazabilidad.registrar(registro_de(
        laura, id_documento=5, detalle="Contrato generado", fecha_hora=cuando))
    leidos = repo_trazabilidad.del_colaborador(laura.id_colaborador)

    assert guardado.id_registro == 1
    assert leidos == [guardado]
    assert (leidos[0].tipo_documento, leidos[0].evento) == (CONTRATO, EventoTrazabilidad.GENERADO)
    assert (leidos[0].id_documento, leidos[0].numero_documento) == (5, "PS-2026-0001")
    assert (leidos[0].detalle, leidos[0].usuario) == ("Contrato generado", "ADMINISTRATIVO")
    assert leidos[0].fecha_hora == cuando


def test_consultas_por_colaborador_y_por_documento_en_orden(repo_trazabilidad, laura):
    repo_trazabilidad.registrar(registro_de(laura, id_documento=1))
    repo_trazabilidad.registrar(registro_de(laura, EventoTrazabilidad.ENVIO_FALLIDO,
                                            id_documento=1))
    repo_trazabilidad.registrar(registro_de(laura, tipo=CUENTA, id_documento=1,
                                            numero_documento="7"))
    repo_trazabilidad.registrar(registro_de(laura, EventoTrazabilidad.ENVIADO, id_documento=1))

    assert [r.evento.value for r in repo_trazabilidad.del_documento(CONTRATO, 1)] == [
        "GENERADO", "ENVIO_FALLIDO", "ENVIADO"]
    assert [r.numero_documento for r in repo_trazabilidad.del_documento(CUENTA, 1)] == ["7"]
    assert len(repo_trazabilidad.del_colaborador(laura.id_colaborador)) == 4
    assert repo_trazabilidad.del_colaborador(999) == []


@pytest.mark.parametrize("sentencia", [
    "UPDATE registro_trazabilidad SET detalle = 'alterado'",
    "UPDATE registro_trazabilidad SET evento = 'ENVIADO' WHERE id_registro = 1",
    "DELETE FROM registro_trazabilidad",
    "DELETE FROM registro_trazabilidad WHERE id_registro = 1",
])
def test_tr02_el_trigger_rechaza_modificar_o_borrar_un_registro(motor, repo_trazabilidad, laura,
                                                               sentencia):
    """RF-16: la trazabilidad no se puede modificar ni borrar, ni siquiera con SQL directo."""
    original = repo_trazabilidad.registrar(registro_de(laura, id_documento=1,
                                                       detalle="Contrato generado"))

    with pytest.raises(DBAPIError, match="trazabilidad no se puede modificar ni borrar"), \
            motor.begin() as conexion:
        conexion.execute(text(sentencia))

    assert repo_trazabilidad.del_colaborador(laura.id_colaborador) == [original]


def test_guardar_el_contrato_con_su_registro_en_una_transaccion(repo_contratos,
                                                                repo_trazabilidad, laura):
    contrato = repo_contratos.guardar(contrato_de(laura), registro_de(laura))

    registros = repo_trazabilidad.del_documento(CONTRATO, contrato.id_contrato)
    assert len(registros) == 1
    assert registros[0].id_documento == contrato.id_contrato
    assert registros[0].numero_documento == "PS-2026-0001"


def test_bd06_si_falla_el_registro_no_queda_el_contrato(motor, repo_contratos, laura):
    """Atomicidad: el registro no se puede guardar (le falta el usuario) y el contrato tampoco."""
    with pytest.raises(ErrorPersistencia):
        repo_contratos.guardar(contrato_de(laura), registro_de(laura, usuario=None))

    assert _filas(motor, "contrato") == 0
    assert _filas(motor, "registro_trazabilidad") == 0
    assert repo_contratos.buscar_por_vinculacion(laura.vinculaciones[0].id_vinculacion) is None


def test_bd06_si_falla_el_contrato_no_queda_el_registro(motor, repo_contratos, laura):
    repo_contratos.guardar(contrato_de(laura), registro_de(laura))

    with pytest.raises(ErrorPersistencia):
        repo_contratos.guardar(contrato_de(laura), registro_de(laura))

    assert _filas(motor, "contrato") == 1
    assert _filas(motor, "registro_trazabilidad") == 1


def test_guardar_la_cuenta_con_su_registro_en_una_transaccion(repo_cuentas, repo_trazabilidad,
                                                              laura):
    cuenta = repo_cuentas.guardar(cuenta_de(laura), registro_de(
        laura, tipo=CUENTA, numero_documento="7", usuario="SISTEMA"))

    registros = repo_trazabilidad.del_documento(CUENTA, cuenta.id_cuenta)
    assert [(r.id_documento, r.numero_documento, r.usuario) for r in registros] == [
        (cuenta.id_cuenta, "7", "SISTEMA")]


def test_bd06_si_falla_el_registro_no_queda_la_cuenta(motor, repo_cuentas, laura):
    """Atomicidad: sin registro de trazabilidad no queda la cuenta ni se gasta el consecutivo."""
    with pytest.raises(ErrorPersistencia):
        repo_cuentas.guardar(cuenta_de(laura), registro_de(laura, tipo=CUENTA, usuario=None))

    assert _filas(motor, "cuenta_cobro") == 0
    assert _filas(motor, "registro_trazabilidad") == 0
    assert repo_cuentas.periodo_procesado(NOVIEMBRE) is False
    assert repo_cuentas.ultimos_consecutivos() == {}


def test_api_el_contrato_y_el_corte_dejan_su_trazabilidad_en_postgresql(cliente_bd,
                                                                      aplicacion_bd):
    id_colaborador, id_vinculacion = registrar(cliente_bd, fecha_inicio="2026-05-01")
    cargar_documentos(cliente_bd, id_colaborador)

    contrato = cliente_bd.post(
        f"/colaboradores/{id_colaborador}/vinculaciones/{id_vinculacion}/contrato", headers=ADMIN)
    corte = cliente_bd.post("/cuentas-cobro/cortes", json={"periodo": NOVIEMBRE}, headers=ADMIN)

    registros = aplicacion_bd.state.contenedor.repositorios.trazabilidad.del_colaborador(
        id_colaborador)
    numero = contrato.json()["contrato"]["numero"]
    assert (contrato.status_code, corte.status_code) == (201, 201)
    # Desde la HU-05 la API también envía cada documento (a Mailpit) y registra el envío.
    assert [(r.tipo_documento, r.evento.value, r.numero_documento, r.usuario)
            for r in registros] == [
        (CONTRATO, "GENERADO", numero, "ADMINISTRATIVO"),
        (CONTRATO, "ENVIADO", numero, "ADMINISTRATIVO"),
        (CUENTA, "GENERADO", "1", "SISTEMA"),
        (CUENTA, "ENVIADO", "1", "SISTEMA")]
