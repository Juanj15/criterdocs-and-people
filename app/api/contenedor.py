"""Arma los repositorios y los servicios que usa la API, según la configuración.

Es el único sitio que sabe si los datos van a memoria o a PostgreSQL: los
servicios reciben sus repositorios por el constructor y no notan la diferencia.
"""
from dataclasses import dataclass
from typing import Any

from app.configuracion import Configuracion, ConfiguracionInvalida
from app.persistencia.repositorio_colaborador import RepositorioColaboradorMemoria
from app.persistencia.repositorio_contrato import RepositorioContratoMemoria
from app.persistencia.repositorio_plantilla import RepositorioPlantillaMemoria
from app.servicios.servicio_colaborador import ServicioColaborador
from app.servicios.servicio_contrato import ServicioContrato
from app.servicios.servicio_documentos import ServicioDocumentos


@dataclass
class Repositorios:
    """Repositorios de la aplicación; en memoria o en PostgreSQL, con la misma interfaz."""
    colaboradores: Any
    contratos: Any
    plantillas: Any


@dataclass
class Contenedor:
    """Servicios ya conectados a sus repositorios."""
    repositorios: Repositorios
    colaboradores: ServicioColaborador
    documentos: ServicioDocumentos
    contratos: ServicioContrato


def _repositorios(configuracion: Configuracion) -> Repositorios:
    """Escoge dónde se guardan los datos."""
    if configuracion.usa_base_de_datos:
        raise ConfiguracionInvalida(
            "CDP_BD_URL está definida, pero los repositorios de PostgreSQL llegan con CDP-61. "
            "Quite la variable para trabajar en memoria.")
    return Repositorios(colaboradores=RepositorioColaboradorMemoria(),
                        contratos=RepositorioContratoMemoria(),
                        plantillas=RepositorioPlantillaMemoria())


def construir_contenedor(configuracion: Configuracion) -> Contenedor:
    """Crea los repositorios y los servicios de una aplicación."""
    repositorios = _repositorios(configuracion)
    return Contenedor(
        repositorios=repositorios,
        colaboradores=ServicioColaborador(repositorios.colaboradores),
        documentos=ServicioDocumentos(repositorios.colaboradores),
        contratos=ServicioContrato(repositorios.colaboradores, repositorios.contratos,
                                   repositorios.plantillas),
    )
