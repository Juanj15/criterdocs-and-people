"""Casos de la matriz RTF4 para la HU-04, en la pantalla Cuentas de cobro (CDP-64).

CP-41 a CP-51 y CP-55, con el corte del 25/11/2026. Los colaboradores, los documentos y
los contratos se preparan por la API; las cuentas anteriores ("última cuenta 6") se crean
directamente en el repositorio, como si vinieran del Excel que se usa hoy.

CP-52 (falla una de tres cuentas) no se puede forzar desde la pantalla: está en
tests/test_api_cuentas_cobro.py, con el generador de PDF simulado, y en la prueba
unitaria del camino C5.
"""
import pytest
from playwright.sync_api import Page, expect

from tests.apoyo_cuentas import Escenario
from tests.funcionales.e2e.apoyo import (AUXILIAR, agregar_proyecto, cambiar_estado,
                                         cargar_documentos, registrar)

pytestmark = pytest.mark.funcional

NOVIEMBRE = "2026-11"
# Laura trabaja en Conecta Futuro desde mayo: sus seis cuentas anteriores son de mayo a octubre.
DESDE_MAYO = {"fecha_inicio": "2026-05-01"}
CARLOS = {"nombre_completo": "Carlos Pérez", "proyecto": "Talento Tec",
          "fecha_inicio": "2026-09-01", "fecha_fin": "2027-02-28",
          "forma_pago": "VALOR_TOTAL_DIVIDIDO", "valor_mensual": None,
          "valor_total": "18000000", "numero_meses": 6}
SOY_DIGITAL = {"proyecto": "Soy Digital", "cargo": "Analista de datos",
               "fecha_inicio": "2026-06-01", "fecha_fin": "2027-05-31",
               "forma_pago": "HONORARIO_MENSUAL", "valor_mensual": "3000000"}


@pytest.fixture
def escenario(repositorios_limpios):
    """Datos limpios para cada prueba, con acceso a los repositorios para las cuentas históricas."""
    return Escenario(repositorios_limpios.colaboradores, repositorios_limpios.contratos,
                     repositorios_limpios.cuentas)


def contratar(pagina: Page, url: str, id_colaborador: int) -> None:
    """Carga los cuatro documentos y genera el contrato de cada proyecto del colaborador."""
    cargar_documentos(pagina, url, id_colaborador)
    ficha = pagina.request.get(f"{url}/colaboradores/{id_colaborador}", headers=AUXILIAR).json()
    for vinculacion in ficha["colaborador"]["vinculaciones"]:
        respuesta = pagina.request.post(
            f"{url}/colaboradores/{id_colaborador}/vinculaciones/"
            f"{vinculacion['id_vinculacion']}/contrato", headers=AUXILIAR)
        assert respuesta.status == 201


def con_contrato(pagina: Page, url: str, cedula: str, **cambios) -> int:
    """Registra un colaborador (Laura, salvo los cambios pedidos) y le genera su contrato."""
    id_colaborador = registrar(pagina, url, cedula, **{**DESDE_MAYO, **cambios})
    contratar(pagina, url, id_colaborador)
    return id_colaborador


def cuentas_anteriores(escenario: Escenario, id_colaborador: int, cantidad: int) -> None:
    """Deja al colaborador con `cantidad` cuentas ya generadas; la última es la de octubre."""
    escenario.historicas(escenario.colaboradores.buscar_por_id(id_colaborador), cantidad)


def generar_corte(pagina: Page, url: str, periodo: str = NOVIEMBRE) -> None:
    """Abre Cuentas de cobro, escoge el mes y pulsa Generar cuentas del corte."""
    pagina.goto(f"{url}/cuentas")
    pagina.fill("#periodo", periodo)
    pagina.get_by_role("button", name="Generar cuentas del corte").click()
    expect(pagina.locator("#mensaje")).to_be_visible()


def fila(pagina: Page, *textos: str):
    """Fila de la tabla del corte que contiene todos los textos."""
    filas = pagina.locator("#cuentas tr")
    for texto in textos:
        filas = filas.filter(has_text=texto)
    return filas


def test_cp41_cuenta_7_de_laura_por_3_000_000(page: Page, url_aplicacion, escenario):
    laura = con_contrato(page, url_aplicacion, "1037654321")
    cuentas_anteriores(escenario, laura, 6)

    generar_corte(page, url_aplicacion)

    expect(page.locator("#corte")).to_have_text("Corte: 25/11/2026")
    expect(page.locator("#mensaje")).to_have_class("ok")
    expect(page.locator("#mensaje")).to_have_text("1 cuenta generada")
    celdas = fila(page, "Laura Gómez").locator("td")
    expect(celdas.nth(1)).to_have_text("Conecta Futuro")
    expect(celdas.nth(2)).to_have_text("7")
    expect(celdas.nth(3)).to_have_text("30")
    expect(celdas.nth(4)).to_have_text("3.000.000")
    expect(celdas.nth(5).locator(".estado")).to_have_text("GENERADA")
    expect(page.locator("#cuentas tr")).to_have_count(1)


def test_cp41_la_cuenta_generada_se_puede_descargar_en_pdf(page: Page, url_aplicacion,
                                                           escenario):
    laura = con_contrato(page, url_aplicacion, "1037654321")
    cuentas_anteriores(escenario, laura, 6)
    generar_corte(page, url_aplicacion)

    with page.expect_download() as descarga:
        fila(page, "Laura Gómez").get_by_role("button", name="Descargar PDF").click()

    assert descarga.value.suggested_filename == "cuenta_cobro_007_2026-11.pdf"


@pytest.mark.usefixtures("escenario")
def test_cp42_valor_total_de_18_000_000_a_6_meses(page: Page, url_aplicacion):
    con_contrato(page, url_aplicacion, "98000444", **CARLOS)

    generar_corte(page, url_aplicacion)

    expect(fila(page, "Carlos Pérez", "Talento Tec").locator("td").nth(4)).to_have_text(
        "3.000.000")


@pytest.mark.usefixtures("escenario")
def test_cp43_vinculacion_que_inicia_el_16_de_noviembre(page: Page, url_aplicacion):
    con_contrato(page, url_aplicacion, "1037654321", fecha_inicio="2026-11-16")

    generar_corte(page, url_aplicacion)

    celdas = fila(page, "Laura Gómez").locator("td")
    expect(celdas.nth(3)).to_have_text("15")
    expect(celdas.nth(4)).to_have_text("1.500.000")


@pytest.mark.usefixtures("escenario")
def test_cp44_vinculacion_que_termina_el_10_de_noviembre(page: Page, url_aplicacion):
    con_contrato(page, url_aplicacion, "1037654321", fecha_fin="2026-11-10")

    generar_corte(page, url_aplicacion)

    celdas = fila(page, "Laura Gómez").locator("td")
    expect(celdas.nth(3)).to_have_text("10")
    expect(celdas.nth(4)).to_have_text("1.000.000")


@pytest.mark.usefixtures("escenario")
def test_cp45_vinculacion_que_termino_el_31_de_octubre_no_aparece(page: Page, url_aplicacion):
    con_contrato(page, url_aplicacion, "1037654321")
    con_contrato(page, url_aplicacion, "32000333", nombre_completo="Marta Díaz",
                 fecha_fin="2026-10-31")

    generar_corte(page, url_aplicacion)

    expect(page.locator("#mensaje")).to_have_text("1 cuenta generada")
    expect(fila(page, "Laura Gómez")).to_have_count(1)
    expect(fila(page, "Marta Díaz")).to_have_count(0)


@pytest.mark.usefixtures("escenario")
def test_cp46_vinculacion_que_termina_el_1_de_noviembre_cobra_un_dia(page: Page,
                                                                     url_aplicacion):
    con_contrato(page, url_aplicacion, "1037654321", fecha_fin="2026-11-01")

    generar_corte(page, url_aplicacion)

    celdas = fila(page, "Laura Gómez").locator("td")
    expect(celdas.nth(3)).to_have_text("1")
    expect(celdas.nth(4)).to_have_text("100.000")


@pytest.mark.usefixtures("escenario")
def test_cp47_colaborador_inactivo_no_aparece(page: Page, url_aplicacion):
    con_contrato(page, url_aplicacion, "1037654321")
    andres = con_contrato(page, url_aplicacion, "71000111", nombre_completo="Andrés Ruiz")
    cambiar_estado(page, url_aplicacion, andres, "INACTIVO")

    generar_corte(page, url_aplicacion)

    expect(fila(page, "Laura Gómez")).to_have_count(1)
    expect(fila(page, "Andrés Ruiz")).to_have_count(0)


def test_cp48_laura_con_dos_proyectos_recibe_las_cuentas_7_y_8(page: Page, url_aplicacion,
                                                               escenario):
    laura = registrar(page, url_aplicacion, "1037654321", **DESDE_MAYO)
    agregar_proyecto(page, url_aplicacion, laura, **SOY_DIGITAL)
    contratar(page, url_aplicacion, laura)
    cuentas_anteriores(escenario, laura, 6)

    generar_corte(page, url_aplicacion)

    expect(page.locator("#mensaje")).to_have_text("2 cuentas generadas")
    expect(fila(page, "Laura Gómez", "Conecta Futuro").locator("td").nth(2)).to_have_text("7")
    expect(fila(page, "Laura Gómez", "Soy Digital").locator("td").nth(2)).to_have_text("8")


def test_cp49_laura_y_carlos_siguen_cada_uno_su_numeracion(page: Page, url_aplicacion,
                                                           escenario):
    laura = con_contrato(page, url_aplicacion, "1037654321")
    carlos = con_contrato(page, url_aplicacion, "98000444", **CARLOS)
    cuentas_anteriores(escenario, laura, 6)
    cuentas_anteriores(escenario, carlos, 2)

    generar_corte(page, url_aplicacion)

    expect(fila(page, "Laura Gómez").locator("td").nth(2)).to_have_text("7")
    expect(fila(page, "Carlos Pérez").locator("td").nth(2)).to_have_text("3")


def test_cp50_el_segundo_corte_del_mismo_periodo_se_rechaza(page: Page, url_aplicacion,
                                                            escenario):
    laura = con_contrato(page, url_aplicacion, "1037654321")
    cuentas_anteriores(escenario, laura, 6)
    generar_corte(page, url_aplicacion)
    expect(page.locator("#mensaje")).to_have_text("1 cuenta generada")

    page.get_by_role("button", name="Generar cuentas del corte").click()

    expect(page.locator("#mensaje")).to_have_class("error")
    expect(page.locator("#mensaje")).to_have_text("El periodo 2026-11 ya fue procesado")
    expect(page.locator("#cuentas tr")).to_have_count(1)
    expect(fila(page, "Laura Gómez").locator("td").nth(2)).to_have_text("7")


@pytest.mark.usefixtures("escenario")
def test_cp51_corte_de_julio_de_2027_sin_vinculaciones_habilitadas(page: Page, url_aplicacion):
    con_contrato(page, url_aplicacion, "1037654321")

    generar_corte(page, url_aplicacion, "2027-07")

    expect(page.locator("#corte")).to_have_text("Corte: 25/07/2027")
    expect(page.locator("#mensaje")).to_have_class("error")
    expect(page.locator("#mensaje")).to_have_text(
        "No hay vinculaciones habilitadas para el periodo")
    expect(page.locator("#cuentas")).to_have_text("No hay cuentas de cobro en este periodo.")


@pytest.mark.usefixtures("escenario")
def test_cp55_vinculacion_sin_contrato_no_aparece(page: Page, url_aplicacion):
    con_contrato(page, url_aplicacion, "1037654321")
    registrar(page, url_aplicacion, "43000222", nombre_completo="Sofía Restrepo", **DESDE_MAYO)

    generar_corte(page, url_aplicacion)

    expect(page.locator("#mensaje")).to_have_text("1 cuenta generada")
    expect(fila(page, "Laura Gómez")).to_have_count(1)
    expect(fila(page, "Sofía Restrepo")).to_have_count(0)
