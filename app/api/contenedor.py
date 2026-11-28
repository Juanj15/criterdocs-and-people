"""Arma los repositorios y los servicios que usa la API, según la configuración.

Es el único sitio que sabe si los datos van a memoria o a PostgreSQL: los
servicios reciben sus repositorios por el constructor y no notan la diferencia.
"""
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import Engine

from app.configuracion import Configuracion
from app.persistencia.repositorio_colaborador import RepositorioColaboradorMemoria
from app.persistencia.repositorio_contrato import RepositorioContratoMemoria
from app.persistencia.repositorio_cuenta_cobro import RepositorioCuentaCobroMemoria
from app.persistencia.repositorio_plantilla import RepositorioPlantillaMemoria
from app.persistencia.repositorio_trazabilidad import RepositorioTrazabilidadMemoria
from app.persistencia.sql.conexion import crear_motor, crear_sesiones
from app.persistencia.sql.repositorio_colaborador import RepositorioColaboradorSQL
from app.persistencia.sql.repositorio_contrato import RepositorioContratoSQL
from app.persistencia.sql.repositorio_cuenta_cobro import RepositorioCuentaCobroSQL
from app.persistencia.sql.repositorio_plantilla import RepositorioPlantillaSQL
from app.persistencia.sql.repositorio_trazabilidad import RepositorioTrazabilidadSQL
from app.servicios.enviador_correo import (EnviadorCorreo, EnviadorCorreoMemoria,
                                           EnviadorCorreoSMTP)
from app.servicios.servicio_colaborador import ServicioColaborador
from app.servicios.servicio_contrato import ServicioContrato
from app.servicios.servicio_cuenta_cobro import ServicioCuentaCobro
from app.servicios.servicio_documentos import ServicioDocumentos
from app.servicios.servicio_trazabilidad import ServicioTrazabilidad


@dataclass
class Repositorios:
    """Repositorios de la aplicación; en memoria o en PostgreSQL, con la misma interfaz."""
    colaboradores: Any
    contratos: Any
    plantillas: Any
    cuentas: Any
    trazabilidad: Any
    motor: Optional[Engine] = None   # conexión a PostgreSQL; None cuando todo va en memoria


@dataclass
class Contenedor:
    """Servicios ya conectados a sus repositorios."""
    repositorios: Repositorios
    colaboradores: ServicioColaborador
    documentos: ServicioDocumentos
    contratos: ServicioContrato
    cuentas: ServicioCuentaCobro
    trazabilidad: ServicioTrazabilidad
    enviador: EnviadorCorreo


def _repositorios(configuracion: Configuracion) -> Repositorios:
    """Escoge dónde se guardan los datos."""
    if configuracion.usa_base_de_datos:
        motor = crear_motor(configuracion.bd_url)
        sesiones = crear_sesiones(motor)
        return Repositorios(colaboradores=RepositorioColaboradorSQL(sesiones),
                            contratos=RepositorioContratoSQL(sesiones),
                            plantillas=RepositorioPlantillaSQL(sesiones),
                            cuentas=RepositorioCuentaCobroSQL(sesiones),
                            trazabilidad=RepositorioTrazabilidadSQL(sesiones),
                            motor=motor)
    trazabilidad = RepositorioTrazabilidadMemoria()
    return Repositorios(colaboradores=RepositorioColaboradorMemoria(),
                        contratos=RepositorioContratoMemoria(trazabilidad),
                        plantillas=RepositorioPlantillaMemoria(),
                        cuentas=RepositorioCuentaCobroMemoria(trazabilidad),
                        trazabilidad=trazabilidad)


def _enviador(configuracion: Configuracion) -> EnviadorCorreo:
    """Con base de datos se envía por SMTP (Mailpit en desarrollo); sin ella, en memoria."""
    if configuracion.usa_base_de_datos:
        return EnviadorCorreoSMTP(configuracion.smtp_host, configuracion.smtp_puerto,
                                  configuracion.correo_remitente)
    return EnviadorCorreoMemoria()


def construir_contenedor(configuracion: Configuracion) -> Contenedor:
    """Crea los repositorios y los servicios de una aplicación."""
    repositorios = _repositorios(configuracion)
    return Contenedor(
        repositorios=repositorios,
        colaboradores=ServicioColaborador(repositorios.colaboradores),
        documentos=ServicioDocumentos(repositorios.colaboradores),
        contratos=ServicioContrato(repositorios.colaboradores, repositorios.contratos,
                                   repositorios.plantillas),
        cuentas=ServicioCuentaCobro(repositorios.colaboradores, repositorios.contratos,
                                    repositorios.cuentas),
        trazabilidad=ServicioTrazabilidad(repositorios.colaboradores, repositorios.trazabilidad),
        enviador=_enviador(configuracion),
    )
