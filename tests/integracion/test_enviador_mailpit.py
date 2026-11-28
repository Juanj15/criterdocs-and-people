"""EnviadorCorreoSMTP contra Mailpit: el correo llega con el PDF adjunto (CDP-69).

Mailpit recibe en el puerto 1025 y su API está en http://localhost:8025/api/v1.
"""
import os

import httpx
import pytest

from app.servicios.enviador_correo import Correo, EnviadorCorreoSMTP, ErrorEnvioCorreo
from tests.integracion.test_api_postgresql import cargar_documentos, registrar

pytestmark = pytest.mark.integracion

MAILPIT = os.environ.get("CDP_MAILPIT_API", "http://localhost:8025/api/v1")
ADMIN = {"X-Rol": "ADMINISTRATIVO"}
PDF = b"%PDF-1.4 contrato de prueba para Mailpit"


@pytest.fixture
def bandeja():
    """Bandeja de Mailpit vacía. Si no responde, avisa que hay que levantar Docker."""
    try:
        httpx.delete(f"{MAILPIT}/messages", timeout=3)
    except httpx.HTTPError:
        pytest.fail("Mailpit no responde en el puerto 8025. "
                    "Levante Docker con: docker compose up -d", pytrace=False)
    return MAILPIT


def mensajes(bandeja) -> list:
    """Mensajes que hay en la bandeja de Mailpit."""
    return httpx.get(f"{bandeja}/messages", timeout=3).json()["messages"]


def test_el_correo_llega_a_mailpit_con_el_pdf_adjunto(bandeja):
    enviador = EnviadorCorreoSMTP("localhost", 1025, "no-responder@critertec.com")

    enviador.enviar(Correo(
        destinatario="laura.gomez@correo.com",
        asunto="Su contrato de prestación de servicios N.° PS-2026-0001",
        cuerpo="Hola, Laura Gómez. Adjunto encontrará su contrato.",
        nombre_adjunto="contrato_PS-2026-0001.pdf", adjunto=PDF))

    recibidos = mensajes(bandeja)
    detalle = httpx.get(f"{bandeja}/message/{recibidos[0]['ID']}", timeout=3).json()
    adjunto = detalle["Attachments"][0]
    contenido = httpx.get(
        f"{bandeja}/message/{recibidos[0]['ID']}/part/{adjunto['PartID']}", timeout=3).content
    assert len(recibidos) == 1
    assert detalle["Subject"] == "Su contrato de prestación de servicios N.° PS-2026-0001"
    assert detalle["From"]["Address"] == "no-responder@critertec.com"
    assert [para["Address"] for para in detalle["To"]] == ["laura.gomez@correo.com"]
    assert "Adjunto encontrará su contrato." in detalle["Text"]
    assert (adjunto["FileName"], adjunto["ContentType"]) == (
        "contrato_PS-2026-0001.pdf", "application/pdf")
    assert contenido == PDF


def test_un_destinatario_sin_arroba_no_llega_a_mailpit(bandeja):
    enviador = EnviadorCorreoSMTP("localhost", 1025, "no-responder@critertec.com")

    with pytest.raises(ErrorEnvioCorreo):
        enviador.enviar(Correo("pedro.ruiz", "Asunto", "Cuerpo", "contrato.pdf", PDF))

    assert mensajes(bandeja) == []


def test_con_el_servidor_de_correo_caido_lanza_error_de_envio():
    sin_servidor = EnviadorCorreoSMTP("127.0.0.1", 1, "no-responder@critertec.com", espera=2)

    with pytest.raises(ErrorEnvioCorreo):
        sin_servidor.enviar(Correo("laura.gomez@correo.com", "Asunto", "Cuerpo",
                                   "contrato.pdf", PDF))


# ---------- la API completa: PostgreSQL y Mailpit (CDP-72) ----------

def adjunto_de(bandeja, mensaje) -> tuple:
    """Nombre y contenido del primer adjunto de un mensaje de Mailpit."""
    detalle = httpx.get(f"{bandeja}/message/{mensaje['ID']}", timeout=3).json()
    parte = detalle["Attachments"][0]
    contenido = httpx.get(f"{bandeja}/message/{mensaje['ID']}/part/{parte['PartID']}",
                          timeout=3).content
    return parte["FileName"], contenido


def test_api_el_contrato_generado_llega_a_mailpit_con_su_pdf(cliente_bd, bandeja):
    id_colaborador, id_vinculacion = registrar(cliente_bd, fecha_inicio="2026-05-01")
    cargar_documentos(cliente_bd, id_colaborador)

    contrato = cliente_bd.post(
        f"/colaboradores/{id_colaborador}/vinculaciones/{id_vinculacion}/contrato",
        headers=ADMIN).json()

    recibidos = mensajes(bandeja)
    descarga = cliente_bd.get(f"/contratos/{contrato['contrato']['id_contrato']}/pdf",
                              headers=ADMIN).content
    historial = cliente_bd.get(f"/colaboradores/{id_colaborador}/trazabilidad",
                               headers=ADMIN).json()["documentos"]
    assert contrato["envio"] == {"estado": "ENVIADO",
                                 "mensaje": "Documento enviado a laura.gomez@correo.com"}
    assert len(recibidos) == 1
    assert recibidos[0]["Subject"] == (
        f"Su contrato de prestación de servicios N.° {contrato['contrato']['numero']}")
    assert [para["Address"] for para in recibidos[0]["To"]] == ["laura.gomez@correo.com"]
    assert adjunto_de(bandeja, recibidos[0]) == (contrato["contrato"]["nombre_archivo"],
                                                 descarga)
    assert historial[0]["estado_envio"] == "ENVIADO"


def test_api_las_cuentas_del_corte_llegan_a_mailpit(cliente_bd, bandeja):
    id_colaborador, id_vinculacion = registrar(cliente_bd, fecha_inicio="2026-05-01")
    cargar_documentos(cliente_bd, id_colaborador)
    cliente_bd.post(f"/colaboradores/{id_colaborador}/vinculaciones/{id_vinculacion}/contrato",
                    headers=ADMIN)
    httpx.delete(f"{bandeja}/messages", timeout=3)

    corte = cliente_bd.post("/cuentas-cobro/cortes", json={"periodo": "2026-11"},
                            headers=ADMIN).json()

    recibidos = mensajes(bandeja)
    assert corte["envios"] == {"enviados": 1, "fallidos": 0}
    assert [m["Subject"] for m in recibidos] == ["Cuenta de cobro N.° 1, periodo 2026-11"]
    assert adjunto_de(bandeja, recibidos[0])[0] == "cuenta_cobro_001_2026-11.pdf"
    assert adjunto_de(bandeja, recibidos[0])[1].startswith(b"%PDF")


def test_api_correo_sin_arroba_error_y_reenvio_despues_de_corregirlo(cliente_bd, bandeja):
    """CP-60 y CP-61 con la base real y Mailpit: Pedro tiene el correo `pedro.ruiz`."""
    id_colaborador, id_vinculacion = registrar(
        cliente_bd, nombre_completo="Pedro Ruiz", numero_documento="15000555",
        correo="pedro.ruiz", fecha_inicio="2026-05-01")
    cargar_documentos(cliente_bd, id_colaborador)
    ruta_historial = f"/colaboradores/{id_colaborador}/trazabilidad"

    contrato = cliente_bd.post(
        f"/colaboradores/{id_colaborador}/vinculaciones/{id_vinculacion}/contrato",
        headers=ADMIN).json()
    con_error = cliente_bd.get(ruta_historial, headers=ADMIN).json()["documentos"][0]
    sin_correos = mensajes(bandeja)
    cliente_bd.patch(f"/colaboradores/{id_colaborador}",
                     json={"correo": "pedro.ruiz@correo.com"}, headers=ADMIN)
    reenvio = cliente_bd.post(
        f"/documentos/contrato/{contrato['contrato']['id_contrato']}/reenvio", headers=ADMIN)
    repetido = cliente_bd.post(
        f"/documentos/contrato/{contrato['contrato']['id_contrato']}/reenvio", headers=ADMIN)

    corregido = cliente_bd.get(ruta_historial, headers=ADMIN).json()["documentos"][0]
    assert contrato["envio"]["estado"] == "ERROR"
    assert con_error["estado_envio"] == "ERROR"
    assert sin_correos == []
    assert reenvio.status_code == 200
    assert [para["Address"] for para in mensajes(bandeja)[0]["To"]] == ["pedro.ruiz@correo.com"]
    assert corregido["estado_envio"] == "ENVIADO"
    assert [e["evento"] for e in corregido["eventos"]] == ["GENERADO", "ENVIO_FALLIDO", "ENVIADO"]
    assert repetido.status_code == 409
    assert len(mensajes(bandeja)) == 1
