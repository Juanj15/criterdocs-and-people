"""Modelo de datos y migración inicial de Alembic (BD-03, CDP-60)."""
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.persistencia.repositorio_plantilla import PLANTILLAS_BASE
from app.persistencia.sql.modelos import Base
from tests.integracion.conftest import configuracion_alembic

pytestmark = pytest.mark.integracion

COLABORADOR = text(
    "INSERT INTO colaborador (nombre_completo, numero_documento, correo, banco, numero_cuenta, "
    "estado) VALUES ('Laura Gómez', :cedula, 'laura.gomez@correo.com', 'Bancolombia', "
    "'12345678901', 'ACTIVO') RETURNING id_colaborador")
VINCULACION = text(
    "INSERT INTO vinculacion (id_colaborador, proyecto, cargo, fecha_inicio, fecha_fin, "
    "forma_pago, valor_mensual) VALUES (:id_colaborador, :proyecto, 'Docente', '2026-11-01', "
    "'2027-04-30', 'HONORARIO_MENSUAL', 3000000) RETURNING id_vinculacion")
DOCUMENTO = text(
    "INSERT INTO documento_soporte (id_colaborador, tipo, nombre_archivo, contenido, fecha_carga) "
    "VALUES (:id_colaborador, 'RUT', 'rut.pdf', :contenido, '2026-11-27')")
CONTRATO = text(
    "INSERT INTO contrato (id_colaborador, id_vinculacion, numero, proyecto, forma_pago, pdf, "
    "fecha_generacion) VALUES (:id_colaborador, :id_vinculacion, :numero, 'Conecta Futuro', "
    "'HONORARIO_MENSUAL', :pdf, '2026-11-27')")


def _laura(conexion, cedula="1037654321", proyecto="Conecta Futuro"):
    """Inserta a Laura con un proyecto y devuelve (id_colaborador, id_vinculacion)."""
    id_colaborador = conexion.execute(COLABORADOR, {"cedula": cedula}).scalar_one()
    id_vinculacion = conexion.execute(
        VINCULACION, {"id_colaborador": id_colaborador, "proyecto": proyecto}).scalar_one()
    return id_colaborador, id_vinculacion


def test_la_migracion_crea_las_tablas_del_modelo(motor):
    tablas = set(inspect(motor).get_table_names())

    assert {"colaborador", "vinculacion", "documento_soporte", "plantilla_contrato",
            "contrato"} <= tablas


def test_la_migracion_carga_las_dos_plantillas_de_contrato(motor):
    with motor.connect() as conexion:
        filas = conexion.execute(text(
            "SELECT forma_pago, titulo, clausulas, vigente FROM plantilla_contrato")).all()

    plantillas = {fila.forma_pago: fila for fila in filas}
    assert len(filas) == 2
    for forma_pago, base in PLANTILLAS_BASE.items():
        assert plantillas[forma_pago.value].titulo == base.titulo
        assert plantillas[forma_pago.value].clausulas == base.clausulas
        assert plantillas[forma_pago.value].vigente is True


def test_los_modelos_orm_coinciden_con_lo_que_crean_las_migraciones(motor):
    with motor.connect() as conexion:
        diferencias = compare_metadata(MigrationContext.configure(conexion), Base.metadata)

    assert diferencias == []


def test_los_valores_de_la_vinculacion_son_numeric_14_2(motor):
    columnas = {c["name"]: c["type"] for c in inspect(motor).get_columns("vinculacion")}

    for nombre in ("valor_mensual", "valor_total"):
        assert (columnas[nombre].precision, columnas[nombre].scale) == (14, 2)


def test_la_cedula_no_se_puede_repetir(motor):
    with motor.begin() as conexion:
        _laura(conexion)

    with pytest.raises(IntegrityError), motor.begin() as conexion:
        conexion.execute(COLABORADOR, {"cedula": "1037654321"})


def test_un_solo_documento_de_cada_tipo_por_colaborador(motor):
    with motor.begin() as conexion:
        id_colaborador, _ = _laura(conexion)
        conexion.execute(DOCUMENTO, {"id_colaborador": id_colaborador, "contenido": b"%PDF 1"})

    with pytest.raises(IntegrityError), motor.begin() as conexion:
        conexion.execute(DOCUMENTO, {"id_colaborador": id_colaborador, "contenido": b"%PDF 2"})


def test_un_solo_contrato_por_vinculacion(motor):
    with motor.begin() as conexion:
        id_colaborador, id_vinculacion = _laura(conexion)
        conexion.execute(CONTRATO, {"id_colaborador": id_colaborador, "pdf": b"%PDF",
                                    "id_vinculacion": id_vinculacion, "numero": "PS-2026-0001"})

    with pytest.raises(IntegrityError), motor.begin() as conexion:
        conexion.execute(CONTRATO, {"id_colaborador": id_colaborador, "pdf": b"%PDF",
                                    "id_vinculacion": id_vinculacion, "numero": "PS-2026-0002"})


def test_el_numero_de_contrato_no_se_repite(motor):
    with motor.begin() as conexion:
        id_colaborador, primera = _laura(conexion)
        segunda = conexion.execute(VINCULACION, {"id_colaborador": id_colaborador,
                                                 "proyecto": "Soy Digital"}).scalar_one()
        conexion.execute(CONTRATO, {"id_colaborador": id_colaborador, "pdf": b"%PDF",
                                    "id_vinculacion": primera, "numero": "PS-2026-0001"})

    with pytest.raises(IntegrityError), motor.begin() as conexion:
        conexion.execute(CONTRATO, {"id_colaborador": id_colaborador, "pdf": b"%PDF",
                                    "id_vinculacion": segunda, "numero": "PS-2026-0001"})


def test_una_sola_plantilla_vigente_por_forma_de_pago(motor):
    with pytest.raises(IntegrityError), motor.begin() as conexion:
        conexion.execute(text(
            "INSERT INTO plantilla_contrato (forma_pago, titulo, clausulas, vigente) "
            "VALUES ('HONORARIO_MENSUAL', 'Otra', '[]', true)"))


def test_un_estado_desconocido_se_rechaza(motor):
    with pytest.raises(IntegrityError), motor.begin() as conexion:
        conexion.execute(text(
            "INSERT INTO colaborador (nombre_completo, numero_documento, correo, banco, "
            "numero_cuenta, estado) VALUES ('Ana', '1', 'a@b.co', 'Banco', '123', 'RETIRADO')"))


def test_la_migracion_se_puede_deshacer_y_volver_a_aplicar(motor):
    command.downgrade(configuracion_alembic(), "base")
    sin_tablas = set(inspect(motor).get_table_names())
    command.upgrade(configuracion_alembic(), "head")

    assert sin_tablas == {"alembic_version"}
    assert "colaborador" in inspect(motor).get_table_names()
