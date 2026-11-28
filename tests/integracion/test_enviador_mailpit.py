"""EnviadorCorreoSMTP contra Mailpit: el correo llega con el PDF adjunto (CDP-69).

Mailpit recibe en el puerto 1025 y su API está en http://localhost:8025/api/v1.
"""
import os

import httpx
import pytest

from app.servicios.enviador_correo import Correo, EnviadorCorreoSMTP, ErrorEnvioCorreo

pytestmark = pytest.mark.integracion

MAILPIT = os.environ.get("CDP_MAILPIT_API", "http://localhost:8025/api/v1")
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
