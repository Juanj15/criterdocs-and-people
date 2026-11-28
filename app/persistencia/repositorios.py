"""Los repositorios de una aplicación, juntos.

Pueden ser los de memoria o los de PostgreSQL: tienen la misma interfaz (BD-04).
"""
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import Engine


@dataclass
class Repositorios:
    """Repositorios de la aplicación; en memoria o en PostgreSQL, con la misma interfaz."""
    colaboradores: Any
    contratos: Any
    plantillas: Any
    cuentas: Any
    trazabilidad: Any
    motor: Optional[Engine] = None   # conexión a PostgreSQL; None cuando todo va en memoria
