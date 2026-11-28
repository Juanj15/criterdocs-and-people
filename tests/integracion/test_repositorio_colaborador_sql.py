"""RepositorioColaboradorSQL contra PostgreSQL: misma interfaz que el de memoria (CDP-61)."""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.dominio.entidades import (Colaborador, DocumentoSoporte, EstadoColaborador, FormaPago,
                                   TipoDocumento, Vinculacion)
from app.persistencia.repositorio_colaborador import ErrorPersistencia
from app.persistencia.sql.conexion import crear_motor, crear_sesiones
from app.persistencia.sql.repositorio_colaborador import RepositorioColaboradorSQL
from tests.integracion.conftest import URL_PRUEBAS

pytestmark = pytest.mark.integracion


def conecta_futuro(**cambios) -> Vinculacion:
    """Proyecto con honorario mensual."""
    datos = {"proyecto": "Conecta Futuro", "cargo": "Docente",
             "fecha_inicio": date(2026, 11, 1), "fecha_fin": date(2027, 4, 30),
             "forma_pago": FormaPago.HONORARIO_MENSUAL, "valor_mensual": Decimal("3000000")}
    return Vinculacion(**{**datos, **cambios})


def laura(**cambios) -> Colaborador:
    """Laura con un proyecto, sin guardar."""
    datos = {"nombre_completo": "Laura Gómez", "numero_documento": "1037654321",
             "correo": "laura.gomez@correo.com", "banco": "Bancolombia",
             "numero_cuenta": "12345678901", "vinculaciones": [conecta_futuro()]}
    return Colaborador(**{**datos, **cambios})


def _filas(motor, tabla: str) -> int:
    with motor.connect() as conexion:
        return conexion.execute(text(f"SELECT count(*) FROM {tabla}")).scalar_one()


def test_guardar_asigna_los_identificadores(repo_colaboradores):
    guardado = repo_colaboradores.guardar(laura())

    assert guardado.id_colaborador == 1
    assert guardado.vinculaciones[0].id_vinculacion == 1


def test_guardar_y_leer_devuelve_los_mismos_datos(repo_colaboradores):
    guardado = repo_colaboradores.guardar(laura())

    leido = repo_colaboradores.buscar_por_id(guardado.id_colaborador)

    assert leido == guardado
    assert leido.nombre_completo == "Laura Gómez"
    assert leido.estado == EstadoColaborador.ACTIVO
    assert leido.vinculaciones[0].fecha_inicio == date(2026, 11, 1)
    assert leido.vinculaciones[0].forma_pago == FormaPago.HONORARIO_MENSUAL
    assert leido.vinculaciones[0].valor_mensual == Decimal("3000000.00")
    assert leido.vinculaciones[0].valor_total is None


def test_guardar_una_vinculacion_de_valor_total_dividido(repo_colaboradores):
    carlos = laura(nombre_completo="Carlos Pérez", vinculaciones=[conecta_futuro(
        forma_pago=FormaPago.VALOR_TOTAL_DIVIDIDO, valor_mensual=None,
        valor_total=Decimal("18000000"), numero_meses=6)])

    leido = repo_colaboradores.buscar_por_id(repo_colaboradores.guardar(carlos).id_colaborador)

    assert leido.vinculaciones[0].valor_total == Decimal("18000000.00")
    assert leido.vinculaciones[0].numero_meses == 6


def test_buscar_uno_que_no_existe_devuelve_none(repo_colaboradores):
    assert repo_colaboradores.buscar_por_id(999) is None


def test_existe_documento_y_excluir_id(repo_colaboradores):
    guardado = repo_colaboradores.guardar(laura())

    assert repo_colaboradores.existe_documento("1037654321") is True
    assert repo_colaboradores.existe_documento("999") is False
    assert repo_colaboradores.existe_documento(
        "1037654321", excluir_id=guardado.id_colaborador) is False


def test_contar(repo_colaboradores):
    repo_colaboradores.guardar(laura())
    repo_colaboradores.guardar(laura(numero_documento="71000111"))

    assert repo_colaboradores.contar() == 2


def test_actualizar_datos_y_estado_conserva_los_identificadores(repo_colaboradores):
    guardado = repo_colaboradores.guardar(laura())
    guardado.banco = "Davivienda"
    guardado.estado = EstadoColaborador.INACTIVO

    actualizado = repo_colaboradores.guardar(guardado)

    leido = repo_colaboradores.buscar_por_id(guardado.id_colaborador)
    assert actualizado == leido
    assert leido.banco == "Davivienda" and leido.estado == EstadoColaborador.INACTIVO
    assert leido.vinculaciones[0].id_vinculacion == guardado.vinculaciones[0].id_vinculacion
    assert repo_colaboradores.contar() == 1


def test_agregar_un_segundo_proyecto(repo_colaboradores):
    guardado = repo_colaboradores.guardar(laura())
    guardado.vinculaciones.append(conecta_futuro(proyecto="Soy Digital"))

    actualizado = repo_colaboradores.guardar(guardado)

    assert [v.proyecto for v in actualizado.vinculaciones] == ["Conecta Futuro", "Soy Digital"]
    assert [v.id_vinculacion for v in actualizado.vinculaciones] == [1, 2]


def test_cargar_documentos_y_reemplazar_uno_del_mismo_tipo(repo_colaboradores, motor):
    guardado = repo_colaboradores.guardar(laura())
    guardado.documentos[TipoDocumento.CEDULA] = DocumentoSoporte(
        TipoDocumento.CEDULA, "cedula.pdf", b"%PDF cedula", date(2026, 11, 20))
    guardado.documentos[TipoDocumento.RUT] = DocumentoSoporte(
        TipoDocumento.RUT, "rut.pdf", b"%PDF rut", date(2026, 11, 20))
    guardado = repo_colaboradores.guardar(guardado)

    guardado.documentos[TipoDocumento.CEDULA] = DocumentoSoporte(
        TipoDocumento.CEDULA, "cedula_nueva.pdf", b"%PDF otra", date(2026, 11, 27))
    repo_colaboradores.guardar(guardado)

    leido = repo_colaboradores.buscar_por_id(guardado.id_colaborador)
    assert list(leido.documentos) == [TipoDocumento.CEDULA, TipoDocumento.RUT]
    assert leido.documentos[TipoDocumento.CEDULA].nombre_archivo == "cedula_nueva.pdf"
    assert leido.documentos[TipoDocumento.CEDULA].contenido == b"%PDF otra"
    assert leido.documentos[TipoDocumento.CEDULA].fecha_carga == date(2026, 11, 27)
    assert leido.documentos[TipoDocumento.RUT].contenido == b"%PDF rut"
    assert _filas(motor, "documento_soporte") == 2


def test_lo_que_se_lee_es_una_copia(repo_colaboradores):
    guardado = repo_colaboradores.guardar(laura())
    guardado.banco = "Banco que no se guardó"

    assert repo_colaboradores.buscar_por_id(guardado.id_colaborador).banco == "Bancolombia"


def test_una_cedula_repetida_se_convierte_en_error_de_persistencia(repo_colaboradores):
    repo_colaboradores.guardar(laura())

    with pytest.raises(ErrorPersistencia):
        repo_colaboradores.guardar(laura())

    assert repo_colaboradores.contar() == 1


def test_actualizar_uno_que_no_existe_es_un_error_de_persistencia(repo_colaboradores):
    with pytest.raises(ErrorPersistencia, match="999"):
        repo_colaboradores.guardar(laura(id_colaborador=999))


def test_bd06_si_falla_una_parte_no_queda_nada(repo_colaboradores, motor):
    """Atomicidad: el colaborador y sus proyectos se guardan todos o ninguno."""
    con_proyecto_invalido = laura(vinculaciones=[
        conecta_futuro(), conecta_futuro(proyecto="Soy Digital", fecha_fin=None)])

    with pytest.raises(ErrorPersistencia):
        repo_colaboradores.guardar(con_proyecto_invalido)

    assert _filas(motor, "colaborador") == 0
    assert _filas(motor, "vinculacion") == 0


def test_bd06_una_actualizacion_que_falla_deja_los_datos_como_estaban(repo_colaboradores):
    guardado = repo_colaboradores.guardar(laura())
    guardado.banco = "Davivienda"
    guardado.vinculaciones.append(conecta_futuro(proyecto="Soy Digital", fecha_fin=None))

    with pytest.raises(ErrorPersistencia):
        repo_colaboradores.guardar(guardado)

    leido = repo_colaboradores.buscar_por_id(guardado.id_colaborador)
    assert leido.banco == "Bancolombia"
    assert len(leido.vinculaciones) == 1


def test_rnf08_los_datos_se_leen_con_un_repositorio_nuevo(repo_colaboradores):
    """Lo guardado sobrevive a reiniciar la aplicación: otra conexión lo encuentra."""
    guardado = repo_colaboradores.guardar(laura())

    otro_repositorio = RepositorioColaboradorSQL(crear_sesiones(crear_motor(URL_PRUEBAS)))

    assert otro_repositorio.buscar_por_id(guardado.id_colaborador) == guardado


def test_bd07_sin_conexion_lanza_error_de_persistencia():
    sin_base = RepositorioColaboradorSQL(crear_sesiones(crear_motor(
        "postgresql+psycopg://cdp:cdp_local@127.0.0.1:1/cdp?connect_timeout=2")))

    with pytest.raises(ErrorPersistencia):
        sin_base.buscar_por_id(1)
    with pytest.raises(ErrorPersistencia):
        sin_base.guardar(laura())
