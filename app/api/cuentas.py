"""Endpoints de la HU-04: cuentas de cobro (CDP-35)."""
import re
from pathlib import Path
from typing import Optional

from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel

from app.api.comun import Sesion, responder
from app.dominio.entidades import USUARIO_SISTEMA, CuentaCobro, TipoDocumentoGenerado
from app.dominio.periodo import PATRON_PERIODO, fecha_de_corte
from app.dominio.resultado import Resultado
from app.servicios.formato import fecha
from app.servicios.servicio_cuenta_cobro import ResumenCorte

rutas = APIRouter()
WEB = Path(__file__).resolve().parent.parent / "web"


class SolicitudCorte(BaseModel):
    """Periodo del corte que se quiere generar, como `2026-11`."""
    periodo: Optional[str] = None


def _periodo_invalido(periodo: Optional[str]) -> Optional[JSONResponse]:
    """El periodo se valida aquí, antes de llegar al servicio: debe ser AAAA-MM."""
    if periodo and re.match(PATRON_PERIODO, periodo):
        return None
    return JSONResponse(status_code=422, content={
        "codigo": "PERIODO_INVALIDO", "mensaje": "El periodo debe tener el formato AAAA-MM",
        "detalle": ["periodo"]})


def _cuenta(cuenta: CuentaCobro, colaborador: str) -> dict:
    return {"id_cuenta": cuenta.id_cuenta, "id_colaborador": cuenta.id_colaborador,
            "colaborador": colaborador, "id_vinculacion": cuenta.id_vinculacion,
            "proyecto": cuenta.proyecto, "consecutivo": cuenta.consecutivo,
            "periodo": cuenta.periodo, "dias": cuenta.dias, "valor": int(cuenta.valor),
            "estado": cuenta.estado.value,
            "fecha_generacion": cuenta.fecha_generacion.isoformat(),
            "nombre_archivo": cuenta.nombre_archivo}


def _cuentas(resumen: ResumenCorte) -> list:
    return [_cuenta(cuenta, resumen.colaboradores.get(cuenta.id_colaborador, ""))
            for cuenta in resumen.generadas]


def _corte(resultado: Resultado, periodo: str, **adicional) -> JSONResponse:
    """Respuesta de un corte o de la consulta de un periodo."""
    if not resultado.exito:
        return responder(resultado)
    resumen = resultado.datos
    return responder(
        resultado, periodo=periodo, corte=fecha(fecha_de_corte(periodo)), **adicional,
        cuentas=_cuentas(resumen),
        errores=[{"colaborador": e.colaborador, "proyecto": e.proyecto, "motivo": e.motivo}
                 for e in resumen.errores])


@rutas.get("/cuentas", response_class=HTMLResponse)
def pantalla_cuentas():
    """Pantalla de cuentas de cobro: corte del mes y tabla de cuentas (CDP-63)."""
    return (WEB / "cuentas.html").read_text(encoding="utf-8")


@rutas.post("/cuentas-cobro/cortes")
def generar_corte(solicitud: SolicitudCorte, sesion: Sesion):
    """Genera las cuentas de cobro del periodo (botón del auxiliar) y las envía por correo.

    El envío se dispara aquí, fuera de generar_cuentas_del_periodo(), para no cambiar su
    grafo. El resumen cuenta los correos que no se pudieron enviar (EN-05).
    """
    invalido = _periodo_invalido(solicitud.periodo)
    if invalido:
        return invalido
    resultado = sesion.servicios.cuentas.generar_corte(solicitud.periodo, sesion.usuario)
    if not resultado.exito:
        return responder(resultado)
    resumen = sesion.servicios.envios.enviar_varios(
        TipoDocumentoGenerado.CUENTA_COBRO,
        [cuenta.id_cuenta for cuenta in resultado.datos.generadas], USUARIO_SISTEMA)
    return _corte(resultado, solicitud.periodo,
                  envios={"enviados": resumen.enviados, "fallidos": resumen.fallidos})


@rutas.get("/cuentas-cobro")
def cuentas_del_periodo(sesion: Sesion, periodo: Optional[str] = None):
    """Cuentas de cobro de un periodo."""
    invalido = _periodo_invalido(periodo)
    if invalido:
        return invalido
    return _corte(sesion.servicios.cuentas.consultar_periodo(periodo, sesion.usuario), periodo)


@rutas.get("/colaboradores/{id_colaborador}/cuentas-cobro")
def cuentas_del_colaborador(id_colaborador: int, sesion: Sesion):
    """Cuentas de cobro de un colaborador, de la primera a la última."""
    resultado = sesion.servicios.cuentas.del_colaborador(id_colaborador, sesion.usuario)
    if not resultado.exito:
        return responder(resultado)
    return responder(resultado, cuentas=_cuentas(resultado.datos))


@rutas.get("/cuentas-cobro/{id_cuenta}/pdf")
def descargar_cuenta(id_cuenta: int, sesion: Sesion):
    """Descarga el PDF de una cuenta de cobro."""
    resultado = sesion.servicios.cuentas.descargar(id_cuenta, sesion.usuario)
    if not resultado.exito:
        return responder(resultado)
    cuenta = resultado.datos
    return Response(content=cuenta.pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{cuenta.nombre_archivo}"'})
