"""API de CriterDocs and People - HU-01 (colaboradores) y HU-02 (documentos y contratos).

Mientras no exista el inicio de sesión (sprint futuro), el rol del usuario se
envía en el encabezado X-Rol para poder probar el control de acceso.
"""
import logging
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel

from app.api import cuentas, envios, trazabilidad
from app.api.comun import Sesion, responder
from app.api.contenedor import construir_contenedor
from app.configuracion import Configuracion
from app.dominio.entidades import (Colaborador, Contrato, EstadoColaborador, FormaPago,
                                   TipoDocumentoGenerado)
from app.persistencia.repositorio_colaborador import ErrorPersistencia
from app.servicios.servicio_documentos import Archivo, validar_documentos

logger = logging.getLogger(__name__)
rutas = APIRouter()
WEB = Path(__file__).resolve().parent.parent / "web"
FORMULARIO = WEB / "registro.html"

class SolicitudEdicion(BaseModel):
    """Datos personales o bancarios que se quieren cambiar."""
    nombre_completo: Optional[str] = None
    numero_documento: Optional[str] = None
    correo: Optional[str] = None
    banco: Optional[str] = None
    numero_cuenta: Optional[str] = None


class SolicitudVinculacion(BaseModel):
    """Nuevo proyecto para un colaborador existente."""
    proyecto: Optional[str] = None
    cargo: Optional[str] = None
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    forma_pago: Optional[FormaPago] = None
    valor_mensual: Optional[Decimal] = None
    valor_total: Optional[Decimal] = None
    numero_meses: Optional[int] = None


class SolicitudEstado(BaseModel):
    """Nuevo estado del colaborador: ACTIVO o INACTIVO."""
    estado: Optional[EstadoColaborador] = None


class SolicitudRegistro(BaseModel):
    """Datos que llegan desde el formulario de registro."""
    nombre_completo: Optional[str] = None
    numero_documento: Optional[str] = None
    correo: Optional[str] = None
    banco: Optional[str] = None
    numero_cuenta: Optional[str] = None
    proyecto: Optional[str] = None
    cargo: Optional[str] = None
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    forma_pago: Optional[FormaPago] = None
    valor_mensual: Optional[Decimal] = None
    valor_total: Optional[Decimal] = None
    numero_meses: Optional[int] = None


def _ficha(colaborador: Colaborador) -> dict:
    """Datos que se muestran al consultar; la cuenta bancaria va enmascarada."""
    cuenta = colaborador.numero_cuenta
    return {
        "id_colaborador": colaborador.id_colaborador,
        "nombre_completo": colaborador.nombre_completo,
        "numero_documento": colaborador.numero_documento,
        "correo": colaborador.correo,
        "banco": colaborador.banco,
        "numero_cuenta": "*" * (len(cuenta) - 4) + cuenta[-4:],
        "estado": colaborador.estado.value,
        "vinculaciones": [{
            "id_vinculacion": v.id_vinculacion,
            "proyecto": v.proyecto,
            "cargo": v.cargo,
            "fecha_inicio": v.fecha_inicio.isoformat(),
            "fecha_fin": v.fecha_fin.isoformat(),
            "forma_pago": v.forma_pago.value,
        } for v in colaborador.vinculaciones],
    }


def _documentos(colaborador: Colaborador) -> dict:
    """Estado de los cuatro documentos obligatorios (HU-02)."""
    faltantes = validar_documentos(colaborador)
    return {
        "documentos": [{"tipo": d.tipo.value, "descripcion": d.tipo.descripcion,
                        "nombre_archivo": d.nombre_archivo,
                        "fecha_carga": d.fecha_carga.isoformat()}
                       for d in colaborador.documentos.values()],
        "faltantes": [tipo.descripcion for tipo in faltantes],
        "completos": not faltantes,
    }


def _contrato(contrato: Contrato) -> dict:
    return {"id_contrato": contrato.id_contrato, "id_vinculacion": contrato.id_vinculacion,
            "numero": contrato.numero,
            "proyecto": contrato.proyecto, "forma_pago": contrato.forma_pago.value,
            "fecha_generacion": contrato.fecha_generacion.isoformat(),
            "nombre_archivo": contrato.nombre_archivo}


def _respuesta(resultado, **adicional) -> JSONResponse:
    cuerpo = dict(adicional)
    datos = resultado.datos
    if isinstance(datos, Colaborador):
        cuerpo["id_colaborador"] = datos.id_colaborador
    if resultado.codigo == "COLABORADOR_ENCONTRADO":
        cuerpo["colaborador"] = _ficha(datos)
    if resultado.codigo in ("DOCUMENTO_CARGADO", "DOCUMENTOS_CONSULTADOS"):
        cuerpo.update(_documentos(datos))
    if isinstance(datos, Contrato):
        cuerpo["contrato"] = _contrato(datos)
    if resultado.codigo == "HISTORIAL_CONSULTADO":
        cuerpo["contratos"] = [_contrato(c) for c in datos]
    return responder(resultado, **cuerpo)


@rutas.get("/", response_class=HTMLResponse)
def formulario_registro():
    """Formulario web de registro de colaboradores (CDP-21)."""
    return FORMULARIO.read_text(encoding="utf-8")


@rutas.get("/ficha", response_class=HTMLResponse)
def pantalla_ficha():
    """Ficha del colaborador: consultar, editar, agregar proyecto y estado (CDP-46)."""
    return (WEB / "ficha.html").read_text(encoding="utf-8")


@rutas.get("/comun.js")
def script_comun():
    """Funciones compartidas por las pantallas, incluido el selector de perfil (CDP-47)."""
    return Response((WEB / "comun.js").read_text(encoding="utf-8"),
                    media_type="text/javascript")


@rutas.get("/comun.css")
def estilos_comunes():
    """Estilos comunes: los mismos colores de mensajes y errores en todo el sistema."""
    return Response((WEB / "comun.css").read_text(encoding="utf-8"), media_type="text/css")


@rutas.post("/colaboradores")
def registrar_colaborador(solicitud: SolicitudRegistro, sesion: Sesion):
    """Registra un colaborador con su primera vinculación (HU-01)."""
    return _respuesta(sesion.servicios.colaboradores.registrar(solicitud.model_dump(),
                                                               sesion.usuario))


@rutas.patch("/colaboradores/{id_colaborador}")
def editar_colaborador(id_colaborador: int, solicitud: SolicitudEdicion, sesion: Sesion):
    """Edita los datos personales o bancarios de un colaborador (RF-03)."""
    cambios = solicitud.model_dump(exclude_unset=True)
    return _respuesta(sesion.servicios.colaboradores.editar(id_colaborador, cambios,
                                                            sesion.usuario))


@rutas.post("/colaboradores/{id_colaborador}/vinculaciones")
def agregar_vinculacion(id_colaborador: int, solicitud: SolicitudVinculacion, sesion: Sesion):
    """Agrega un nuevo proyecto a un colaborador existente."""
    return _respuesta(sesion.servicios.colaboradores.agregar_vinculacion(
        id_colaborador, solicitud.model_dump(), sesion.usuario))


@rutas.get("/colaboradores/{id_colaborador}")
def consultar_colaborador(id_colaborador: int, sesion: Sesion):
    """Consulta un colaborador con sus proyectos (CDP-43)."""
    return _respuesta(sesion.servicios.colaboradores.consultar(id_colaborador, sesion.usuario))


@rutas.patch("/colaboradores/{id_colaborador}/estado")
def cambiar_estado(id_colaborador: int, solicitud: SolicitudEstado, sesion: Sesion):
    """Activa o desactiva un colaborador (RF-04, CDP-43)."""
    if solicitud.estado is None:
        return JSONResponse(status_code=422, content={
            "codigo": "CAMPOS_FALTANTES", "mensaje": "Faltan campos obligatorios",
            "detalle": ["estado"]})
    return _respuesta(sesion.servicios.colaboradores.cambiar_estado(
        id_colaborador, solicitud.estado, sesion.usuario))


# ---------- HU-02: documentos de soporte y contratos ----------

@rutas.get("/contratos", response_class=HTMLResponse)
def pantalla_contratos():
    """Pantalla de documentos y contratos (CDP-27)."""
    return (WEB / "contratos.html").read_text(encoding="utf-8")


@rutas.post("/colaboradores/{id_colaborador}/documentos")
async def cargar_documento(id_colaborador: int, sesion: Sesion,
                           tipo: Optional[str] = Form(default=None),
                           archivo: Optional[UploadFile] = File(default=None)):
    """Carga un documento de soporte en PDF (CDP-25)."""
    faltantes = [nombre for nombre, valor in (("tipo", tipo), ("archivo", archivo)) if not valor]
    if faltantes:
        return JSONResponse(status_code=422, content={
            "codigo": "CAMPOS_FALTANTES", "mensaje": "Faltan campos obligatorios",
            "detalle": faltantes})
    contenido = await archivo.read()
    return _respuesta(sesion.servicios.documentos.cargar(
        id_colaborador, tipo, Archivo(archivo.filename or "", contenido), sesion.usuario))


@rutas.get("/colaboradores/{id_colaborador}/documentos")
def consultar_documentos(id_colaborador: int, sesion: Sesion):
    """Documentos cargados y los que faltan (CDP-26)."""
    return _respuesta(sesion.servicios.documentos.consultar(id_colaborador, sesion.usuario))


@rutas.post("/colaboradores/{id_colaborador}/vinculaciones/{id_vinculacion}/contrato")
def generar_contrato(id_colaborador: int, id_vinculacion: int, sesion: Sesion):
    """Genera el contrato en PDF de una vinculación (CDP-27) y lo envía por correo (HU-05).

    El envío se dispara aquí, después de que el servicio responde, para no cambiar el
    grafo de generar_contrato(). Si el correo falla, el contrato queda generado.
    """
    resultado = sesion.servicios.contratos.generar_contrato(id_colaborador, id_vinculacion,
                                                            sesion.usuario)
    if resultado.codigo != "CONTRATO_GENERADO":
        return _respuesta(resultado)
    envio = sesion.servicios.envios.enviar(
        TipoDocumentoGenerado.CONTRATO, resultado.datos.id_contrato, sesion.usuario.rol.value)
    return _respuesta(resultado, envio=envios.estado_del_envio_automatico(envio))


@rutas.get("/colaboradores/{id_colaborador}/contratos")
def historial_contratos(id_colaborador: int, sesion: Sesion):
    """Historial de contratos del colaborador (CDP-28)."""
    return _respuesta(sesion.servicios.contratos.historial(id_colaborador, sesion.usuario))


@rutas.get("/contratos/{id_contrato}/pdf")
def descargar_contrato(id_contrato: int, sesion: Sesion):
    """Descarga el PDF de un contrato."""
    resultado = sesion.servicios.contratos.descargar(id_contrato, sesion.usuario)
    if not resultado.exito:
        return _respuesta(resultado)
    contrato = resultado.datos
    return Response(content=contrato.pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{contrato.nombre_archivo}"'})


def _error_de_persistencia(request: Request, error: ErrorPersistencia) -> JSONResponse:
    """Falla de la base de datos que ningún servicio atrapó: 500 con un mensaje entendible.

    Los servicios de HU-01 y HU-02 leen, y a veces guardan, fuera de un try. Para no
    cambiar sus grafos de la RTF3, esos errores se convierten aquí.
    """
    logger.error("Error de persistencia en %s %s: %s", request.method, request.url.path, error)
    return JSONResponse(status_code=500, content={
        "codigo": "ERROR_PERSISTENCIA",
        "mensaje": "No fue posible completar la operación, intente de nuevo", "detalle": []})


def crear_app(configuracion: Optional[Configuracion] = None) -> FastAPI:
    """Crea la aplicación con sus propios repositorios y servicios.

    Sin argumentos usa la configuración de arranque (archivo .env y variables de
    entorno): si CDP_BD_URL no está definida, todo queda en memoria. Las pruebas crean
    aplicaciones aparte con la configuración que necesitan, sin leer el .env y sin
    compartir datos entre ellas.
    """
    aplicacion = FastAPI(title="CriterDocs and People", version="0.1.0")
    aplicacion.state.contenedor = construir_contenedor(
        configuracion or Configuracion.del_arranque())
    aplicacion.include_router(rutas)
    aplicacion.include_router(cuentas.rutas)
    aplicacion.include_router(trazabilidad.rutas)
    aplicacion.include_router(envios.rutas)
    aplicacion.add_exception_handler(ErrorPersistencia, _error_de_persistencia)
    return aplicacion


app = crear_app()
