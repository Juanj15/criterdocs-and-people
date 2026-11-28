"""Casos funcionales de la HU-05 y la HU-06 (CDP-72).

La RTF4 no los diseñó; siguen su numeración: CP-58 a CP-63. Las acciones del usuario
pasan por las pantallas Documentos y contratos y Ficha del colaborador. CP-62 y CP-63 se
revisan por la API, porque la pantalla no ofrece esas acciones.
"""
import re

import pytest
from playwright.sync_api import Page, expect

from tests.funcionales.e2e.apoyo import (AUXILIAR, abrir_contratos, abrir_ficha,
                                         cargar_documentos, registrar)

pytestmark = pytest.mark.funcional

SIN_ENVIAR = ("Contrato generado, pero no se pudo enviar el correo. "
              "Puede reenviarlo desde el historial documental.")
PEDRO = {"nombre_completo": "Pedro Ruiz", "correo": "pedro.ruiz"}


def con_documentos(pagina: Page, url: str, cedula: str, **cambios) -> int:
    """Registra un colaborador (Laura, salvo los cambios) con sus cuatro documentos."""
    id_colaborador = registrar(pagina, url, cedula, **cambios)
    cargar_documentos(pagina, url, id_colaborador)
    return id_colaborador


def generar_contrato(pagina: Page, url: str, id_colaborador: int) -> None:
    """El auxiliar pulsa Generar contrato en Documentos y contratos."""
    abrir_contratos(pagina, url, id_colaborador)
    pagina.get_by_role("button", name="Generar contrato").click()
    expect(pagina.locator("#mensaje")).to_be_visible()


def historial(pagina: Page):
    """Filas de la sección Historial documental de la ficha."""
    return pagina.locator("#historial_documental tr")


def documentos_por_api(pagina: Page, url: str, id_colaborador: int) -> list:
    respuesta = pagina.request.get(f"{url}/colaboradores/{id_colaborador}/trazabilidad",
                                   headers=AUXILIAR)
    return respuesta.json()["documentos"]


def test_cp58_el_contrato_generado_aparece_en_el_historial_como_enviado(page: Page,
                                                                      url_aplicacion,
                                                                      cedula_nueva):
    laura = con_documentos(page, url_aplicacion, cedula_nueva)

    generar_contrato(page, url_aplicacion, laura)
    expect(page.locator("#mensaje")).to_have_class("ok")
    expect(page.locator("#mensaje")).to_contain_text("Contrato generado")
    abrir_ficha(page, url_aplicacion, laura)

    numero = documentos_por_api(page, url_aplicacion, laura)[0]["numero"]
    celdas = historial(page).first.locator("td")
    expect(historial(page)).to_have_count(1)
    expect(celdas.nth(0)).to_have_text(re.compile(r"^\d{2}/\d{2}/\d{4} \d{2}:\d{2}$"))
    expect(celdas.nth(1)).to_have_text("Contrato")
    expect(celdas.nth(2)).to_have_text(numero)
    expect(celdas.nth(3).locator(".estado")).to_have_text("ENVIADO")
    expect(page.get_by_role("button", name="Reenviar")).to_have_count(0)


@pytest.mark.perfil("DIRECCION")
def test_cp59_la_direccion_ve_el_historial_sin_el_boton_reenviar(page: Page, url_aplicacion,
                                                                cedula_nueva):
    laura = con_documentos(page, url_aplicacion, cedula_nueva)
    pedro = con_documentos(page, url_aplicacion, "9" + cedula_nueva[1:], **PEDRO)
    for id_colaborador in (laura, pedro):
        ficha = page.request.get(f"{url_aplicacion}/colaboradores/{id_colaborador}",
                                 headers=AUXILIAR).json()["colaborador"]
        page.request.post(
            f"{url_aplicacion}/colaboradores/{id_colaborador}/vinculaciones/"
            f"{ficha['vinculaciones'][0]['id_vinculacion']}/contrato", headers=AUXILIAR)

    abrir_ficha(page, url_aplicacion, laura)
    expect(historial(page).first.locator(".estado")).to_have_text("ENVIADO")
    expect(page.get_by_role("button", name="Reenviar")).to_have_count(0)

    # Ni siquiera cuando el documento está en ERROR: reenviar es solo del auxiliar.
    abrir_ficha(page, url_aplicacion, pedro)
    expect(historial(page).first.locator(".estado")).to_have_text("ERROR")
    expect(page.get_by_role("button", name="Reenviar")).to_be_hidden()


def test_cp60_correo_sin_arroba_el_contrato_se_genera_pero_no_se_envia(page: Page,
                                                                     url_aplicacion,
                                                                     cedula_nueva):
    """El registro permite `pedro.ruiz` por el hallazgo 4 (CP-14), que sigue abierto."""
    pedro = con_documentos(page, url_aplicacion, cedula_nueva, **PEDRO)

    generar_contrato(page, url_aplicacion, pedro)

    expect(page.locator("#mensaje")).to_have_class("error")
    expect(page.locator("#mensaje")).to_have_text(SIN_ENVIAR)
    expect(page.locator("#historial")).to_contain_text("Descargar PDF")   # el contrato sí quedó
    abrir_ficha(page, url_aplicacion, pedro)
    expect(historial(page).first.locator(".estado")).to_have_text("ERROR")
    expect(historial(page).first.get_by_role("button", name="Reenviar")).to_be_visible()


def test_cp61_corregir_el_correo_y_reenviar_deja_el_documento_enviado(page: Page,
                                                                    url_aplicacion,
                                                                    cedula_nueva):
    pedro = con_documentos(page, url_aplicacion, cedula_nueva, **PEDRO)
    generar_contrato(page, url_aplicacion, pedro)
    abrir_ficha(page, url_aplicacion, pedro)

    page.fill('#datos [name="correo"]', "pedro.ruiz@correo.com")
    page.get_by_role("button", name="Guardar cambios").click()
    expect(page.locator("#mensaje")).to_contain_text("Colaborador actualizado")
    historial(page).first.get_by_role("button", name="Reenviar").click()

    expect(page.locator("#mensaje")).to_have_class("ok")
    expect(page.locator("#mensaje")).to_contain_text("Documento enviado a pedro.ruiz@correo.com")
    expect(historial(page).first.locator(".estado")).to_have_text("ENVIADO")
    expect(page.get_by_role("button", name="Reenviar")).to_have_count(0)
    eventos = documentos_por_api(page, url_aplicacion, pedro)[0]["eventos"]
    assert [e["evento"] for e in eventos] == ["GENERADO", "ENVIO_FALLIDO", "ENVIADO"]


def test_cp62_reenviar_un_documento_ya_enviado_responde_409(page: Page, url_aplicacion,
                                                           cedula_nueva):
    laura = con_documentos(page, url_aplicacion, cedula_nueva)
    generar_contrato(page, url_aplicacion, laura)
    documento = documentos_por_api(page, url_aplicacion, laura)[0]

    respuesta = page.request.post(
        f"{url_aplicacion}/documentos/contrato/{documento['id_documento']}/reenvio",
        headers=AUXILIAR)

    assert respuesta.status == 409
    assert respuesta.json()["codigo"] == "ENVIO_NO_REQUERIDO"
    assert respuesta.json()["mensaje"] == "El documento ya fue enviado"
    assert documentos_por_api(page, url_aplicacion, laura)[0] == documento


@pytest.mark.parametrize("metodo", ["put", "delete"])
def test_cp63_la_trazabilidad_no_se_puede_modificar_ni_borrar(page: Page, url_aplicacion,
                                                             cedula_nueva, metodo):
    laura = con_documentos(page, url_aplicacion, cedula_nueva)
    generar_contrato(page, url_aplicacion, laura)
    antes = documentos_por_api(page, url_aplicacion, laura)

    respuesta = getattr(page.request, metodo)(
        f"{url_aplicacion}/colaboradores/{laura}/trazabilidad", headers=AUXILIAR)

    assert respuesta.status == 405
    assert documentos_por_api(page, url_aplicacion, laura) == antes
    abrir_ficha(page, url_aplicacion, laura)
    expect(historial(page)).to_have_count(1)
    expect(historial(page).first.locator(".estado")).to_have_text("ENVIADO")
