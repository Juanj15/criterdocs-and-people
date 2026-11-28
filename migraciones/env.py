"""Entorno de Alembic: de dónde sale la conexión y contra qué modelos se compara.

La URL se toma, en este orden, de la configuración que le pasan las pruebas
(`config.attributes["url"]`) o de la variable CDP_BD_URL, que también se puede
dejar en el archivo .env.
"""
import os
from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import create_engine, pool

from app.persistencia.sql.modelos import Base

load_dotenv()
config = context.config
target_metadata = Base.metadata

# Desde la terminal se muestran los mensajes de Alembic; las pruebas dejan su propio registro.
if config.config_file_name and not config.attributes.get("url"):
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def _url() -> str:
    url = config.attributes.get("url") or os.environ.get("CDP_BD_URL")
    if not url:
        raise RuntimeError(
            "Falta la variable CDP_BD_URL. Copie .env.example como .env o defínala en la terminal.")
    return url


def migrar_sin_conexion() -> None:
    """Genera el SQL sin conectarse (alembic upgrade head --sql)."""
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def migrar_con_conexion() -> None:
    """Aplica las migraciones en la base."""
    motor = create_engine(_url(), poolclass=pool.NullPool)
    with motor.connect() as conexion:
        context.configure(connection=conexion, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    motor.dispose()


if context.is_offline_mode():
    migrar_sin_conexion()
else:
    migrar_con_conexion()
