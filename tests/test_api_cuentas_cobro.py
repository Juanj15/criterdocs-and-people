"""Endpoints de la HU-04: corte, consulta por periodo y por colaborador, y descarga (CDP-35).

Cada prueba usa su propia aplicación en memoria, porque el corte de un periodo se
gasta una sola vez.
"""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.api.main import crear_app
from app.configuracion import Configuracion
from app.servicios.generador_pdf import ErrorGeneracionPDF, GeneradorPDF
from tests.apoyo_cuentas import NOVIEMBRE, PDF, Escenario, proyecto, proyecto_valor_total

ADMIN = {"X-Rol": "ADMINISTRATIVO"}
DIRECCION = {"X-Rol": "DIRECCION"}


@pytest.fixture
def aplicacion():
    return crear_app(Configuracion())


@pytest.fixture
def cliente(aplicacion):
    return TestClient(aplicacion)


@pytest.fixture
def escenario(aplicacion):
    repositorios = aplicacion.state.contenedor.repositorios
    return Escenario(repositorios.colaboradores, repositorios.contratos, repositorios.cuentas)


def generar(cliente, periodo=NOVIEMBRE, rol=None):
    """Pide el corte del periodo."""
    return cliente.post("/cuentas-cobro/cortes", json={"periodo": periodo},
                        headers=ADMIN if rol is None else rol)


def test_generar_el_corte_devuelve_201_con_el_resumen(cliente, escenario):
    laura = escenario.colaborador("Laura Gómez", "1037654321", historicas=6)

    respuesta = generar(cliente)

    cuerpo = respuesta.json()
    assert respuesta.status_code == 201
    assert cuerpo["codigo"] == "CORTE_PROCESADO"
    assert cuerpo["mensaje"] == "1 cuenta generada"
    assert (cuerpo["periodo"], cuerpo["corte"]) == ("2026-11", "25/11/2026")
    assert cuerpo["errores"] == []
    assert cuerpo["cuentas"] == [{
        "id_cuenta": 7, "id_colaborador": laura.id_colaborador, "colaborador": "Laura Gómez",
        "id_vinculacion": laura.vinculaciones[0].id_vinculacion, "proyecto": "Conecta Futuro",
        "consecutivo": 7, "periodo": "2026-11", "dias": 30, "valor": 3000000,
        "estado": "GENERADA", "fecha_generacion": cuerpo["cuentas"][0]["fecha_generacion"],
        "nombre_archivo": "cuenta_cobro_007_2026-11.pdf"}]


def test_el_segundo_corte_del_mismo_periodo_devuelve_409(cliente, escenario):
    escenario.colaborador("Laura Gómez", "1037654321")
    generar(cliente)

    respuesta = generar(cliente)

    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "PERIODO_YA_PROCESADO"
    assert respuesta.json()["mensaje"] == "El periodo 2026-11 ya fue procesado"


def test_un_periodo_sin_vinculaciones_habilitadas_devuelve_409(cliente, escenario):
    escenario.colaborador("Laura Gómez", "1037654321")

    respuesta = generar(cliente, "2027-07")

    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "SIN_VINCULACIONES_HABILITADAS"
    assert respuesta.json()["mensaje"] == "No hay vinculaciones habilitadas para el periodo"


@pytest.mark.parametrize("periodo", ["2026-13", "2026-00", "noviembre", "2026-1", "26-11",
                                     "2026-11-25", "", None])
def test_un_periodo_que_no_es_aaaa_mm_devuelve_422(cliente, periodo):
    respuesta = generar(cliente, periodo)

    assert respuesta.status_code == 422
    assert respuesta.json() == {"codigo": "PERIODO_INVALIDO",
                                "mensaje": "El periodo debe tener el formato AAAA-MM",
                                "detalle": ["periodo"]}


def test_el_corte_sin_cuerpo_devuelve_422_de_periodo_invalido(cliente):
    respuesta = cliente.post("/cuentas-cobro/cortes", json={}, headers=ADMIN)

    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "PERIODO_INVALIDO"


def test_solo_el_auxiliar_genera_el_corte(cliente, escenario):
    escenario.colaborador("Laura Gómez", "1037654321")

    assert generar(cliente, rol=DIRECCION).status_code == 403
    assert generar(cliente, rol={}).status_code == 403
    assert cliente.get(f"/cuentas-cobro?periodo={NOVIEMBRE}", headers=ADMIN).json()[
        "cuentas"] == []


def test_cp52_falla_una_de_tres_cuentas_y_las_otras_dos_se_generan(cliente, escenario):
    """CP-52 no se puede forzar desde la pantalla: se prueba aquí con el generador simulado
    y en la unitaria del camino C5 (test_bucle_error_en_medio_falla_la_segunda_de_tres)."""
    escenario.colaborador("Laura Gómez", "1037654321", historicas=6)
    escenario.colaborador("Carlos Pérez", "98000444", proyecto_valor_total(), historicas=2)
    escenario.colaborador("Sofía Restrepo", "43000222", proyecto("Soy Digital"))

    def falla_la_de_carlos(_generador, _titulo, parrafos):
        if any("Carlos Pérez" in parrafo for parrafo in parrafos):
            raise ErrorGeneracionPDF("se cayó el servicio de PDF")
        return PDF

    with patch.object(GeneradorPDF, "generar", autospec=True, side_effect=falla_la_de_carlos):
        respuesta = generar(cliente)

    cuerpo = respuesta.json()
    assert respuesta.status_code == 201
    assert cuerpo["mensaje"] == "2 cuentas generadas y 1 con error"
    assert [(c["colaborador"], c["consecutivo"]) for c in cuerpo["cuentas"]] == [
        ("Laura Gómez", 7), ("Sofía Restrepo", 1)]
    assert cuerpo["errores"] == [{"colaborador": "Carlos Pérez", "proyecto": "Talento Tec",
                                  "motivo": "No se pudo generar el PDF de la cuenta"}]


def test_consultar_las_cuentas_del_periodo(cliente, escenario):
    escenario.colaborador("Laura Gómez", "1037654321", proyecto(), proyecto("Soy Digital"),
                          historicas=6)
    generar(cliente)

    respuesta = cliente.get("/cuentas-cobro", params={"periodo": NOVIEMBRE}, headers=DIRECCION)

    cuerpo = respuesta.json()
    assert respuesta.status_code == 200
    assert cuerpo["codigo"] == "CUENTAS_DEL_PERIODO"
    assert (cuerpo["periodo"], cuerpo["corte"]) == ("2026-11", "25/11/2026")
    assert [(c["colaborador"], c["proyecto"], c["consecutivo"]) for c in cuerpo["cuentas"]] == [
        ("Laura Gómez", "Conecta Futuro", 7), ("Laura Gómez", "Soy Digital", 8)]


def test_consultar_el_periodo_sin_rol_o_con_periodo_invalido(cliente):
    sin_rol = cliente.get("/cuentas-cobro", params={"periodo": NOVIEMBRE})
    invalido = cliente.get("/cuentas-cobro", params={"periodo": "2026-13"}, headers=ADMIN)
    sin_periodo = cliente.get("/cuentas-cobro", headers=ADMIN)

    assert sin_rol.status_code == 403
    assert invalido.status_code == 422 and invalido.json()["codigo"] == "PERIODO_INVALIDO"
    assert sin_periodo.status_code == 422 and sin_periodo.json()["codigo"] == "PERIODO_INVALIDO"


def test_consultar_las_cuentas_de_un_colaborador(cliente, escenario):
    laura = escenario.colaborador("Laura Gómez", "1037654321", historicas=6)
    generar(cliente)

    respuesta = cliente.get(f"/colaboradores/{laura.id_colaborador}/cuentas-cobro",
                            headers=DIRECCION)
    inexistente = cliente.get("/colaboradores/999/cuentas-cobro", headers=ADMIN)
    sin_rol = cliente.get(f"/colaboradores/{laura.id_colaborador}/cuentas-cobro")

    assert respuesta.status_code == 200
    assert [c["consecutivo"] for c in respuesta.json()["cuentas"]] == [1, 2, 3, 4, 5, 6, 7]
    assert respuesta.json()["cuentas"][0]["colaborador"] == "Laura Gómez"
    assert inexistente.status_code == 404
    assert sin_rol.status_code == 403


def test_descargar_el_pdf_de_una_cuenta(cliente, escenario):
    escenario.colaborador("Laura Gómez", "1037654321", historicas=6)
    id_cuenta = generar(cliente).json()["cuentas"][0]["id_cuenta"]

    descarga = cliente.get(f"/cuentas-cobro/{id_cuenta}/pdf", headers=DIRECCION)
    inexistente = cliente.get("/cuentas-cobro/999/pdf", headers=ADMIN)
    sin_rol = cliente.get(f"/cuentas-cobro/{id_cuenta}/pdf")

    assert descarga.status_code == 200
    assert descarga.headers["content-type"] == "application/pdf"
    assert 'filename="cuenta_cobro_007_2026-11.pdf"' in descarga.headers["content-disposition"]
    assert descarga.content.startswith(b"%PDF") and b"CUENTA DE COBRO" in descarga.content
    assert inexistente.status_code == 404
    assert inexistente.json()["codigo"] == "CUENTA_NO_ENCONTRADA"
    assert sin_rol.status_code == 403
