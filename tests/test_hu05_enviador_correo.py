"""Pruebas de HU-05: EnviadorCorreo y plantillas de correo (CDP-69).

El enviador es una clase separada, como GeneradorPDF, para poder simular sus fallas.
El análisis está en docs/pruebas/HU-05.md, sección 4.
"""
import smtplib
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.api.contenedor import construir_contenedor
from app.configuracion import Configuracion
from app.dominio.entidades import Colaborador, Contrato, CuentaCobro, FormaPago
from app.servicios.enviador_correo import (Correo, EnviadorCorreo, EnviadorCorreoMemoria,
                                           EnviadorCorreoSMTP, ErrorEnvioCorreo)
from app.servicios.plantillas_correo import correo_de_la_cuenta, correo_del_contrato

PDF = b"%PDF-1.4 contrato de prueba"


def correo(destinatario="laura.gomez@correo.com") -> Correo:
    return Correo(destinatario=destinatario, asunto="Su contrato N.° PS-2026-0001",
                  cuerpo="Adjunto encontrará su contrato.",
                  nombre_adjunto="contrato_PS-2026-0001.pdf", adjunto=PDF)


@pytest.fixture
def smtp():
    """smtplib.SMTP simulado: devuelve la conexión que usa el enviador dentro del `with`."""
    with patch("app.servicios.enviador_correo.smtplib.SMTP") as clase:
        yield clase


@pytest.fixture
def enviador_smtp():
    return EnviadorCorreoSMTP("localhost", 1025, "no-responder@critertec.com")


# ---------- enviador en memoria (EN-02) ----------

def test_el_enviador_en_memoria_guarda_los_mensajes():
    enviador = EnviadorCorreoMemoria()

    enviador.enviar(correo())
    enviador.enviar(correo("carlos@correo.com"))

    assert [m.destinatario for m in enviador.mensajes] == ["laura.gomez@correo.com",
                                                           "carlos@correo.com"]
    assert enviador.mensajes[0].adjunto == PDF


@pytest.mark.parametrize("destinatario", ["laura.gomez", "pedro.ruiz", "", "laura@", "@correo.com",
                                          "laura gomez@correo.com", "laura@correo"])
def test_en01_un_destinatario_con_formato_invalido_se_rechaza(destinatario):
    enviador = EnviadorCorreoMemoria()

    with pytest.raises(ErrorEnvioCorreo, match="no tiene un formato válido"):
        enviador.enviar(correo(destinatario))

    assert not enviador.mensajes


def test_los_enviadores_son_un_enviador_de_correo():
    """Así las pruebas pueden reemplazarlos con Mock(spec=EnviadorCorreo)."""
    assert issubclass(EnviadorCorreoMemoria, EnviadorCorreo)
    assert issubclass(EnviadorCorreoSMTP, EnviadorCorreo)


def test_el_enviador_base_no_sabe_entregar_por_si_solo():
    """Cada implementación define cómo entrega; la base solo revisa el destinatario."""
    with pytest.raises(NotImplementedError):
        EnviadorCorreo().enviar(correo())


# ---------- enviador SMTP (EN-01, EN-02) ----------

def test_smtp_envia_el_mensaje_con_el_pdf_adjunto(smtp, enviador_smtp):
    enviador_smtp.enviar(correo())

    conexion = smtp.return_value.__enter__.return_value
    mensaje = conexion.send_message.call_args.args[0]
    adjunto = next(mensaje.iter_attachments())
    smtp.assert_called_once_with("localhost", 1025, timeout=10)
    assert mensaje["From"] == "no-responder@critertec.com"
    assert mensaje["To"] == "laura.gomez@correo.com"
    assert mensaje["Subject"] == "Su contrato N.° PS-2026-0001"
    assert "Adjunto encontrará su contrato." in mensaje.get_body().get_content()
    assert adjunto.get_filename() == "contrato_PS-2026-0001.pdf"
    assert adjunto.get_content_type() == "application/pdf"
    assert adjunto.get_content() == PDF


def test_smtp_no_se_conecta_si_el_destinatario_es_invalido(smtp, enviador_smtp):
    with pytest.raises(ErrorEnvioCorreo):
        enviador_smtp.enviar(correo("laura.gomez"))

    smtp.assert_not_called()


@pytest.mark.parametrize("falla", [
    pytest.param(ConnectionRefusedError("conexión rechazada"), id="servidor-caido"),
    pytest.param(TimeoutError("timed out"), id="timeout-de-10-s"),
    pytest.param(smtplib.SMTPServerDisconnected("se cerró la conexión"), id="desconexion"),
])
def test_smtp_convierte_las_fallas_de_conexion_en_error_de_envio(smtp, enviador_smtp, falla):
    smtp.side_effect = falla

    with pytest.raises(ErrorEnvioCorreo, match=str(falla)):
        enviador_smtp.enviar(correo())


def test_smtp_convierte_el_destinatario_rechazado_en_error_de_envio(smtp, enviador_smtp):
    conexion = smtp.return_value.__enter__.return_value
    conexion.send_message.side_effect = smtplib.SMTPRecipientsRefused(
        {"laura.gomez@correo.com": (550, b"buzon inexistente")})

    with pytest.raises(ErrorEnvioCorreo):
        enviador_smtp.enviar(correo())


# ---------- plantillas de correo (EN-03) ----------

@pytest.fixture
def laura():
    return Colaborador(nombre_completo="Laura Gómez", numero_documento="1037654321",
                       correo="laura.gomez@correo.com", banco="Bancolombia",
                       numero_cuenta="12345678901", id_colaborador=1)


def test_en03_plantilla_del_correo_del_contrato(laura):
    contrato = Contrato(id_colaborador=1, id_vinculacion=1, numero="PS-2026-0001",
                        proyecto="Conecta Futuro", forma_pago=FormaPago.HONORARIO_MENSUAL,
                        pdf=PDF, fecha_generacion=date(2026, 11, 27), id_contrato=1)

    mensaje = correo_del_contrato(laura, contrato)

    assert mensaje.destinatario == "laura.gomez@correo.com"
    assert mensaje.asunto == "Su contrato de prestación de servicios N.° PS-2026-0001"
    assert "Laura Gómez" in mensaje.cuerpo and "Conecta Futuro" in mensaje.cuerpo
    assert (mensaje.nombre_adjunto, mensaje.adjunto) == ("contrato_PS-2026-0001.pdf", PDF)


def test_en03_plantilla_del_correo_de_la_cuenta_de_cobro(laura):
    cuenta = CuentaCobro(id_colaborador=1, id_vinculacion=1, consecutivo=7, periodo="2026-11",
                         proyecto="Conecta Futuro", dias=30, valor=Decimal("3000000"), pdf=PDF,
                         fecha_generacion=date(2026, 11, 25), id_cuenta=7)

    mensaje = correo_de_la_cuenta(laura, cuenta)

    assert mensaje.destinatario == "laura.gomez@correo.com"
    assert mensaje.asunto == "Cuenta de cobro N.° 7, periodo 2026-11"
    assert "Laura Gómez" in mensaje.cuerpo and "$3.000.000" in mensaje.cuerpo
    assert "Conecta Futuro" in mensaje.cuerpo
    assert (mensaje.nombre_adjunto, mensaje.adjunto) == ("cuenta_cobro_007_2026-11.pdf", PDF)


# ---------- qué enviador usa la aplicación (BD-02) ----------

def test_sin_cdp_bd_url_la_aplicacion_usa_el_enviador_en_memoria():
    assert isinstance(construir_contenedor(Configuracion()).enviador, EnviadorCorreoMemoria)


def test_con_cdp_bd_url_la_aplicacion_usa_el_enviador_smtp_configurado():
    configuracion = Configuracion(bd_url="postgresql+psycopg://cdp:clave@localhost:5433/cdp",
                                  smtp_host="mailpit", smtp_puerto=2525,
                                  correo_remitente="contratacion@critertec.com")

    enviador = construir_contenedor(configuracion).enviador

    assert isinstance(enviador, EnviadorCorreoSMTP)
    assert vars(enviador) == {"host": "mailpit", "puerto": 2525,
                              "remitente": "contratacion@critertec.com", "espera": 10}
