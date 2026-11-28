"""Lo que comparten todos los endpoints: quién hace la petición y cómo se responde.

Mientras no exista el inicio de sesión, el rol del usuario llega en el encabezado
X-Rol. Cada servicio devuelve un Resultado con un código de negocio, y CODIGOS_HTTP
dice con qué código HTTP se responde cada uno.
"""
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.responses import JSONResponse

from app.api.contenedor import Contenedor
from app.dominio.entidades import Rol, Usuario
from app.dominio.resultado import Resultado

CODIGOS_HTTP = {
    "COLABORADOR_REGISTRADO": 201,
    "ACCESO_NO_AUTORIZADO": 403,
    "CAMPOS_FALTANTES": 422,
    "DATOS_INVALIDOS": 422,
    "COLABORADOR_EXISTENTE": 409,
    "ERROR_GUARDADO": 500,
    "COLABORADOR_ACTUALIZADO": 200,
    "VINCULACION_AGREGADA": 201,
    "COLABORADOR_NO_ENCONTRADO": 404,
    "COLABORADOR_INACTIVO": 409,
    "VINCULACION_DUPLICADA": 409,
    "COLABORADOR_ENCONTRADO": 200,
    "ESTADO_ACTUALIZADO": 200,
    "ESTADO_SIN_CAMBIO": 409,
    "DOCUMENTO_CARGADO": 201,
    "DOCUMENTOS_CONSULTADOS": 200,
    "FORMATO_NO_PERMITIDO": 415,
    "CONTRATO_GENERADO": 201,
    "VINCULACION_NO_HABILITADA": 409,
    "DOCUMENTOS_FALTANTES": 422,
    "CONTRATO_EXISTENTE": 409,
    "SIN_PLANTILLA": 409,
    "ERROR_PDF": 500,
    "HISTORIAL_CONSULTADO": 200,
    "CONTRATO_ENCONTRADO": 200,
    "CONTRATO_NO_ENCONTRADO": 404,
    "CORTE_PROCESADO": 201,
    "PERIODO_YA_PROCESADO": 409,
    "SIN_VINCULACIONES_HABILITADAS": 409,
    "CUENTAS_DEL_PERIODO": 200,
    "CUENTAS_DEL_COLABORADOR": 200,
    "CUENTA_ENCONTRADA": 200,
    "CUENTA_NO_ENCONTRADA": 404,
    "TRAZABILIDAD_CONSULTADA": 200,
    "DOCUMENTO_ENVIADO": 200,
    "ENVIO_FALLIDO": 502,
    "ENVIO_NO_REQUERIDO": 409,
    "DOCUMENTO_NO_ENCONTRADO": 404,
}


def usuario_de(x_rol: str) -> Usuario:
    """Usuario simulado a partir del encabezado X-Rol (mientras no hay login).

    Si el encabezado no llega o no es un rol conocido, el usuario queda sin rol.
    Antes cualquier valor se tomaba como DIRECCION (hallazgo de caja negra, CDP-43).
    """
    try:
        rol = Rol(x_rol)
    except ValueError:
        rol = None
    return Usuario(id_usuario=0, nombre="usuario de prueba", rol=rol)


@dataclass
class Peticion:
    """Lo que necesita cada endpoint: los servicios de la aplicación y quién hace la petición."""
    servicios: Contenedor
    usuario: Usuario


def _peticion(request: Request, x_rol: str = Header(default="")) -> Peticion:
    """Toma los servicios de la aplicación que atiende la petición y el rol del encabezado."""
    return Peticion(request.app.state.contenedor, usuario_de(x_rol))


Sesion = Annotated[Peticion, Depends(_peticion)]


def responder(resultado: Resultado, **datos) -> JSONResponse:
    """Respuesta JSON de un Resultado: código, mensaje y detalle, más los datos indicados."""
    cuerpo = {"codigo": resultado.codigo, "mensaje": resultado.mensaje,
              "detalle": resultado.detalle, **datos}
    return JSONResponse(status_code=CODIGOS_HTTP[resultado.codigo], content=cuerpo)
