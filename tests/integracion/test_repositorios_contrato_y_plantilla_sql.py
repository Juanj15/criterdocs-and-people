"""RepositorioContratoSQL y RepositorioPlantillaSQL contra PostgreSQL (CDP-61)."""
from datetime import date

import pytest

from app.dominio.entidades import Contrato, FormaPago
from app.persistencia.repositorio_colaborador import ErrorPersistencia
from app.persistencia.repositorio_plantilla import PLANTILLAS_BASE
from tests.integracion.test_repositorio_colaborador_sql import conecta_futuro, laura

pytestmark = pytest.mark.integracion


@pytest.fixture
def laura_guardada(repo_colaboradores):
    """Laura con dos proyectos ya guardados."""
    return repo_colaboradores.guardar(laura(vinculaciones=[
        conecta_futuro(), conecta_futuro(proyecto="Soy Digital")]))


def contrato_de(colaborador, indice=0, numero="PS-2026-0001") -> Contrato:
    """Contrato sin guardar para uno de los proyectos del colaborador."""
    vinculacion = colaborador.vinculaciones[indice]
    return Contrato(id_colaborador=colaborador.id_colaborador,
                    id_vinculacion=vinculacion.id_vinculacion, numero=numero,
                    proyecto=vinculacion.proyecto, forma_pago=vinculacion.forma_pago,
                    pdf=b"%PDF-1.4 contrato \x00\xff", fecha_generacion=date(2026, 11, 27))


def test_guardar_y_leer_un_contrato_con_su_pdf(repo_contratos, laura_guardada):
    guardado = repo_contratos.guardar(contrato_de(laura_guardada))

    leido = repo_contratos.buscar_por_id(guardado.id_contrato)

    assert guardado.id_contrato == 1
    assert leido == guardado
    assert leido.pdf == b"%PDF-1.4 contrato \x00\xff"
    assert leido.forma_pago == FormaPago.HONORARIO_MENSUAL
    assert leido.fecha_generacion == date(2026, 11, 27)
    assert leido.nombre_archivo == "contrato_PS-2026-0001.pdf"


def test_buscar_un_contrato_que_no_existe_devuelve_none(repo_contratos):
    assert repo_contratos.buscar_por_id(999) is None
    assert repo_contratos.buscar_por_vinculacion(999) is None


def test_buscar_por_vinculacion(repo_contratos, laura_guardada):
    guardado = repo_contratos.guardar(contrato_de(laura_guardada))
    con_contrato, sin_contrato = (v.id_vinculacion for v in laura_guardada.vinculaciones)

    assert repo_contratos.buscar_por_vinculacion(con_contrato) == guardado
    assert repo_contratos.buscar_por_vinculacion(sin_contrato) is None


def test_historial_en_el_orden_en_que_se_generaron(repo_contratos, repo_colaboradores,
                                                    laura_guardada):
    otro = repo_colaboradores.guardar(laura(numero_documento="71000111"))
    repo_contratos.guardar(contrato_de(laura_guardada, 0, "PS-2026-0001"))
    repo_contratos.guardar(contrato_de(otro, 0, "PS-2026-0003"))
    repo_contratos.guardar(contrato_de(laura_guardada, 1, "PS-2026-0002"))

    historial = repo_contratos.historial(laura_guardada.id_colaborador)

    assert [c.numero for c in historial] == ["PS-2026-0001", "PS-2026-0002"]
    assert repo_contratos.historial(999) == []


def test_un_segundo_contrato_de_la_misma_vinculacion_es_error_de_persistencia(repo_contratos,
                                                                               laura_guardada):
    repo_contratos.guardar(contrato_de(laura_guardada, 0, "PS-2026-0001"))

    with pytest.raises(ErrorPersistencia):
        repo_contratos.guardar(contrato_de(laura_guardada, 0, "PS-2026-0009"))

    assert len(repo_contratos.historial(laura_guardada.id_colaborador)) == 1


def test_un_numero_de_contrato_repetido_es_error_de_persistencia(repo_contratos, laura_guardada):
    repo_contratos.guardar(contrato_de(laura_guardada, 0, "PS-2026-0001"))

    with pytest.raises(ErrorPersistencia):
        repo_contratos.guardar(contrato_de(laura_guardada, 1, "PS-2026-0001"))


@pytest.mark.parametrize("forma_pago", list(FormaPago))
def test_plantilla_vigente_para_cada_forma_de_pago(repo_plantillas, forma_pago):
    plantilla = repo_plantillas.vigente_para(forma_pago)

    assert plantilla == PLANTILLAS_BASE[forma_pago]


def test_desactivar_una_plantilla_la_deja_sin_vigencia(repo_plantillas):
    repo_plantillas.desactivar(FormaPago.HONORARIO_MENSUAL)

    assert repo_plantillas.vigente_para(FormaPago.HONORARIO_MENSUAL) is None
    assert repo_plantillas.vigente_para(FormaPago.VALOR_TOTAL_DIVIDIDO) is not None
