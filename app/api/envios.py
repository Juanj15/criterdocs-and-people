"""Endpoints de la HU-05: reenvío manual de un documento (CDP-71).

El envío automático no tiene endpoint propio: lo dispara la API después de generar un
contrato o las cuentas de un corte (ver main.py y cuentas.py).
"""
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.api.comun import Sesion, responder
from app.dominio.entidades import TipoDocumentoGenerado
from app.dominio.resultado import Resultado

rutas = APIRouter()
# Cómo se escribe cada tipo de documento en la ruta.
TIPOS = {"contrato": TipoDocumentoGenerado.CONTRATO,
         "cuenta-cobro": TipoDocumentoGenerado.CUENTA_COBRO}


def estado_del_envio_automatico(envio: Resultado) -> dict:
    """Resumen del envío que se agrega a la respuesta de un documento recién generado.

    Un envío fallido no deshace el documento (EN-05): se informa aquí y se puede
    reenviar desde el historial documental.
    """
    if envio.exito:
        return {"estado": "ENVIADO", "mensaje": envio.mensaje}
    return {"estado": "ERROR", "mensaje": f"{envio.mensaje}: {', '.join(envio.detalle)}"}


@rutas.post("/documentos/{tipo}/{id_documento}/reenvio")
def reenviar_documento(tipo: str, id_documento: int, sesion: Sesion):
    """Reenvía un contrato o una cuenta de cobro cuyo envío falló (solo el auxiliar)."""
    if tipo not in TIPOS:
        return JSONResponse(status_code=404, content={
            "codigo": "DOCUMENTO_NO_ENCONTRADO", "mensaje": "El documento no existe",
            "detalle": ["tipo"]})
    return responder(sesion.servicios.envios.reenviar(TIPOS[tipo], id_documento, sesion.usuario))
