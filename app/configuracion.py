"""Configuración de la aplicación por variables de entorno (BD-02).

Si CDP_BD_URL no está definida, la aplicación usa los repositorios en memoria,
como en los primeros sprints. Así `pytest` y Playwright corren sin Docker.
"""
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

from dotenv import load_dotenv

ARCHIVO_ENV = Path(__file__).resolve().parent.parent / ".env"


class ConfiguracionInvalida(Exception):
    """Una variable de entorno tiene un valor que la aplicación no puede usar."""


@dataclass(frozen=True)
class Configuracion:
    """Valores que cambian entre el computador de desarrollo, las pruebas y la demostración."""
    bd_url: Optional[str] = None
    smtp_host: str = "localhost"
    smtp_puerto: int = 1025
    correo_remitente: str = "no-responder@critertec.com"

    @property
    def usa_base_de_datos(self) -> bool:
        """True si hay que usar PostgreSQL; False si se trabaja en memoria."""
        return self.bd_url is not None

    @classmethod
    def del_arranque(cls, archivo_env: Path = ARCHIVO_ENV) -> "Configuracion":
        """Configuración con la que arranca la aplicación.

        Carga el archivo .env, si existe, sin pisar las variables que ya estén definidas
        en la terminal, y después lee el entorno. Así `uvicorn app.api.main:app` usa la
        misma configuración que Alembic sin necesidad de --env-file.
        """
        load_dotenv(archivo_env, override=False)
        return cls.desde_entorno()

    @classmethod
    def desde_entorno(cls, entorno: Optional[Mapping[str, str]] = None) -> "Configuracion":
        """Lee las variables CDP_* del entorno (o del diccionario que se le pase)."""
        entorno = os.environ if entorno is None else entorno
        puerto = entorno.get("CDP_SMTP_PUERTO", str(cls.smtp_puerto))
        try:
            smtp_puerto = int(puerto)
        except ValueError as error:
            raise ConfiguracionInvalida(
                f"CDP_SMTP_PUERTO debe ser un número y llegó '{puerto}'") from error
        return cls(
            bd_url=entorno.get("CDP_BD_URL", "").strip() or None,
            smtp_host=entorno.get("CDP_SMTP_HOST", cls.smtp_host),
            smtp_puerto=smtp_puerto,
            correo_remitente=entorno.get("CDP_CORREO_REMITENTE", cls.correo_remitente),
        )
