"""Repositorio de plantillas de contrato en PostgreSQL.

Las dos plantillas base las carga la migración inicial de Alembic (BD-03).
"""
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.orm import sessionmaker

from app.dominio.entidades import FormaPago, PlantillaContrato
from app.persistencia.sql.conexion import transaccion
from app.persistencia.sql.modelos import PlantillaContratoORM


class RepositorioPlantillaSQL:
    """Plantillas disponibles para generar contratos."""

    def __init__(self, sesiones: sessionmaker) -> None:
        self._sesiones = sesiones

    def vigente_para(self, forma_pago: FormaPago) -> Optional[PlantillaContrato]:
        """Plantilla vigente para la forma de pago, o None si no hay."""
        with transaccion(self._sesiones) as sesion:
            fila = sesion.scalar(select(PlantillaContratoORM).where(
                PlantillaContratoORM.forma_pago == forma_pago.value,
                PlantillaContratoORM.vigente))
            if fila is None:
                return None
            return PlantillaContrato(forma_pago=FormaPago(fila.forma_pago), titulo=fila.titulo,
                                     clausulas=list(fila.clausulas), vigente=fila.vigente)

    def desactivar(self, forma_pago: FormaPago) -> None:
        """Deja la plantilla sin vigencia (por ejemplo, mientras se actualiza el texto)."""
        with transaccion(self._sesiones) as sesion:
            sesion.execute(update(PlantillaContratoORM)
                           .where(PlantillaContratoORM.forma_pago == forma_pago.value)
                           .values(vigente=False))
