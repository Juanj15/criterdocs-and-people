"""Enviador de correo (HU-05).

Está separado de ServicioEnvio, igual que GeneradorPDF, para poder reemplazarlo en las
pruebas por uno que falle a propósito. Hay dos implementaciones: en memoria, para
trabajar sin Docker, y SMTP, que en desarrollo entrega a Mailpit.
"""
import re
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import List

# Algo antes de la arroba, algo después y un punto en el dominio, sin espacios.
PATRON_CORREO = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
ESPERA_SEGUNDOS = 10


class ErrorEnvioCorreo(Exception):
    """No se pudo enviar el correo: servidor caído, tiempo agotado o destinatario rechazado."""


@dataclass
class Correo:
    """Mensaje con un PDF adjunto."""
    destinatario: str
    asunto: str
    cuerpo: str
    nombre_adjunto: str
    adjunto: bytes


class EnviadorCorreo:
    """Revisa el destinatario y entrega el mensaje; cada implementación sabe cómo entregarlo."""

    def enviar(self, correo: Correo) -> None:
        """Envía el correo o lanza ErrorEnvioCorreo.

        Antes de conectarse rechaza un destinatario con formato inválido (por ejemplo,
        sin arroba), para no intentar un envío imposible.
        """
        if not re.match(PATRON_CORREO, correo.destinatario):
            raise ErrorEnvioCorreo(
                f"El correo '{correo.destinatario}' no tiene un formato válido")
        self._entregar(correo)

    def _entregar(self, correo: Correo) -> None:
        raise NotImplementedError


class EnviadorCorreoMemoria(EnviadorCorreo):
    """Guarda los mensajes en una lista. Se usa cuando no hay CDP_BD_URL."""

    def __init__(self) -> None:
        self.mensajes: List[Correo] = []

    def _entregar(self, correo: Correo) -> None:
        self.mensajes.append(correo)


class EnviadorCorreoSMTP(EnviadorCorreo):
    """Envía por SMTP con smtplib. En desarrollo el servidor es Mailpit (puerto 1025)."""

    def __init__(self, host: str, puerto: int, remitente: str,
                 espera: int = ESPERA_SEGUNDOS) -> None:
        self.host = host
        self.puerto = puerto
        self.remitente = remitente
        self.espera = espera

    def _entregar(self, correo: Correo) -> None:
        mensaje = EmailMessage()
        mensaje["From"] = self.remitente
        mensaje["To"] = correo.destinatario
        mensaje["Subject"] = correo.asunto
        mensaje.set_content(correo.cuerpo)
        mensaje.add_attachment(correo.adjunto, maintype="application", subtype="pdf",
                               filename=correo.nombre_adjunto)
        try:
            with smtplib.SMTP(self.host, self.puerto, timeout=self.espera) as conexion:
                conexion.send_message(mensaje)
        except (smtplib.SMTPException, OSError) as error:
            # OSError cubre el servidor caído y el tiempo de espera agotado.
            raise ErrorEnvioCorreo(str(error)) from error
