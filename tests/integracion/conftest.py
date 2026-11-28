"""Base de datos de las pruebas de integración: `cdp_pruebas` del Docker Compose.

Al empezar se borra el esquema y se aplican las migraciones de Alembic; entre una
prueba y otra se vacían las tablas. Necesita `docker compose up -d`.
"""
import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import OperationalError

from app.api.main import crear_app
from app.configuracion import Configuracion
from app.persistencia.sql.conexion import crear_motor, crear_sesiones
from app.persistencia.sql.repositorio_colaborador import RepositorioColaboradorSQL
from app.persistencia.sql.repositorio_contrato import RepositorioContratoSQL
from app.persistencia.sql.repositorio_plantilla import RepositorioPlantillaSQL

RAIZ = Path(__file__).resolve().parents[2]
URL_PRUEBAS = os.environ.get(
    "CDP_BD_URL_PRUEBAS", "postgresql+psycopg://cdp:cdp_local@localhost:5433/cdp_pruebas")
# Tablas que no se vacían: el control de Alembic y las plantillas que carga la migración.
TABLAS_FIJAS = {"alembic_version", "plantilla_contrato"}


def configuracion_alembic(url: str = URL_PRUEBAS) -> Config:
    """Configuración de Alembic apuntando a la base de pruebas."""
    configuracion = Config(str(RAIZ / "alembic.ini"))
    configuracion.set_main_option("script_location", str(RAIZ / "migraciones"))
    configuracion.attributes["url"] = url
    return configuracion


@pytest.fixture(scope="session")
def motor():
    """Conexión a `cdp_pruebas` con el esquema recién creado por las migraciones."""
    motor_pruebas = create_engine(URL_PRUEBAS, connect_args={"connect_timeout": 3})
    try:
        with motor_pruebas.begin() as conexion:
            conexion.execute(text("DROP SCHEMA public CASCADE"))
            conexion.execute(text("CREATE SCHEMA public"))
    except OperationalError:
        pytest.fail("No hay conexión con la base de pruebas (cdp_pruebas en el puerto 5433). "
                    "Levante Docker con: docker compose up -d", pytrace=False)
    command.upgrade(configuracion_alembic(), "head")
    yield motor_pruebas
    motor_pruebas.dispose()


def _vaciar(motor) -> None:
    """Vacía las tablas y deja vigentes las plantillas base."""
    tablas = [tabla for tabla in inspect(motor).get_table_names() if tabla not in TABLAS_FIJAS]
    with motor.begin() as conexion:
        if tablas:
            conexion.execute(text(
                f"TRUNCATE TABLE {', '.join(tablas)} RESTART IDENTITY CASCADE"))
        conexion.execute(text("UPDATE plantilla_contrato SET vigente = true"))


@pytest.fixture(autouse=True)
def base_limpia(motor):
    """Deja las tablas vacías antes y después de cada prueba, sin borrar las plantillas base.

    Se limpia también al terminar para que `cdp_pruebas` quede lista si después se
    levanta la aplicación contra ella (por ejemplo, para correr Newman con PostgreSQL).
    """
    _vaciar(motor)
    yield
    _vaciar(motor)


@pytest.fixture
def motor_del_repositorio(motor):
    """Conexión propia de los repositorios de la prueba (con el esquema ya migrado)."""
    propio = crear_motor(motor.url.render_as_string(hide_password=False))
    yield propio
    propio.dispose()


@pytest.fixture
def sesiones(motor_del_repositorio):
    """Fábrica de sesiones sobre la base de pruebas."""
    return crear_sesiones(motor_del_repositorio)


@pytest.fixture
def repo_colaboradores(sesiones):
    """Repositorio de colaboradores en PostgreSQL."""
    return RepositorioColaboradorSQL(sesiones)


@pytest.fixture
def repo_contratos(sesiones):
    """Repositorio de contratos en PostgreSQL."""
    return RepositorioContratoSQL(sesiones)


@pytest.fixture
def repo_plantillas(sesiones):
    """Repositorio de plantillas en PostgreSQL."""
    return RepositorioPlantillaSQL(sesiones)


@pytest.fixture
def aplicacion_bd(motor):
    """Aplicación conectada a la base de pruebas, como cuando se define CDP_BD_URL."""
    aplicacion = crear_app(Configuracion(
        bd_url=motor.url.render_as_string(hide_password=False)))
    yield aplicacion
    aplicacion.state.contenedor.repositorios.motor.dispose()


@pytest.fixture
def cliente_bd(aplicacion_bd):
    """Cliente de la API sobre la aplicación con PostgreSQL."""
    return TestClient(aplicacion_bd)
