"""Conexión a PostgreSQL y mecanismo de transacción (BD-06, BD-07).

Cada operación pública de un repositorio corre dentro de `transaccion()`: si algo
falla, no queda nada guardado, y el error de la base se convierte en el
ErrorPersistencia que esperan los servicios.
"""
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import Engine, create_engine, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.persistencia.repositorio_colaborador import ErrorPersistencia


def crear_motor(bd_url: str) -> Engine:
    """Conexión a la base indicada. No se conecta hasta la primera consulta.

    Espera la conexión 5 segundos como máximo, salvo que la URL traiga su propio
    `?connect_timeout=`.
    """
    espera = {} if "connect_timeout" in make_url(bd_url).query else {"connect_timeout": 5}
    return create_engine(bd_url, pool_pre_ping=True, connect_args=espera)


def crear_sesiones(motor: Engine) -> sessionmaker:
    """Fábrica de sesiones que comparten los repositorios de una aplicación."""
    return sessionmaker(motor, expire_on_commit=False)


@contextmanager
def transaccion(sesiones: sessionmaker) -> Iterator[Session]:
    """Abre una sesión, confirma al salir y deshace todo si hubo un error."""
    try:
        with sesiones.begin() as sesion:
            yield sesion
    except SQLAlchemyError as error:
        raise ErrorPersistencia(str(error)) from error
