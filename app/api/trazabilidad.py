"""Endpoints de la HU-06: historial documental (CDP-67).

Solo hay consulta: no existe ningún endpoint para modificar o borrar registros (TR-02).
"""
from fastapi import APIRouter

from app.api.comun import Sesion, responder
from app.servicios.servicio_trazabilidad import DocumentoTrazado

rutas = APIRouter()


def documento_trazado(documento: DocumentoTrazado) -> dict:
    """Un documento del historial con su estado de envío y sus eventos ordenados."""
    return {
        "tipo": documento.tipo_documento.value,
        "id_documento": documento.id_documento,
        "numero": documento.numero_documento,
        "fecha_generacion": documento.fecha_generacion.isoformat(timespec="seconds"),
        "estado_envio": documento.estado_envio.value,
        "eventos": [{"evento": e.evento.value, "detalle": e.detalle,
                     "fecha_hora": e.fecha_hora.isoformat(timespec="seconds"),
                     "usuario": e.usuario} for e in documento.eventos],
    }


@rutas.get("/colaboradores/{id_colaborador}/trazabilidad")
def historial_documental(id_colaborador: int, sesion: Sesion):
    """Historial documental del colaborador: documentos generados y su estado de envío."""
    resultado = sesion.servicios.trazabilidad.historial(id_colaborador, sesion.usuario)
    if not resultado.exito:
        return responder(resultado)
    return responder(resultado, documentos=[documento_trazado(d) for d in resultado.datos])
