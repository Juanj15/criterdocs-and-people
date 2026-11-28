"""Repositorio de contratos en PostgreSQL, con la interfaz de RepositorioContratoMemoria."""
from typing import Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.dominio.entidades import Contrato, FormaPago, RegistroTrazabilidad
from app.persistencia.sql.conexion import transaccion
from app.persistencia.sql.modelos import ContratoORM
from app.persistencia.sql.repositorio_trazabilidad import registro_a_fila

CAMPOS = ("id_colaborador", "id_vinculacion", "numero", "proyecto", "pdf", "fecha_generacion")


def contrato_a_entidad(fila: ContratoORM) -> Contrato:
    """Convierte la fila de `contrato` en la entidad del dominio."""
    return Contrato(forma_pago=FormaPago(fila.forma_pago), id_contrato=fila.id_contrato,
                    **{campo: getattr(fila, campo) for campo in CAMPOS})


class RepositorioContratoSQL:
    """Guarda los contratos generados y arma el historial de cada colaborador."""

    def __init__(self, sesiones: sessionmaker) -> None:
        self._sesiones = sesiones

    def guardar(self, contrato: Contrato,
                registro: Optional[RegistroTrazabilidad] = None) -> Contrato:
        """Guarda un contrato nuevo y le asigna su id.

        Si llega un registro de trazabilidad, va en la misma transacción: se guardan los
        dos o ninguno (BD-06).
        """
        with transaccion(self._sesiones) as sesion:
            fila = ContratoORM(forma_pago=contrato.forma_pago.value,
                               **{campo: getattr(contrato, campo) for campo in CAMPOS})
            sesion.add(fila)
            sesion.flush()
            if registro is not None:
                sesion.add(registro_a_fila(registro, fila.id_contrato))
                sesion.flush()
            return contrato_a_entidad(fila)

    def buscar_por_id(self, id_contrato: int) -> Optional[Contrato]:
        """Devuelve el contrato o None."""
        with transaccion(self._sesiones) as sesion:
            fila = sesion.get(ContratoORM, id_contrato)
            return contrato_a_entidad(fila) if fila else None

    def buscar_por_vinculacion(self, id_vinculacion: int) -> Optional[Contrato]:
        """Contrato de una vinculación, si ya se generó."""
        with transaccion(self._sesiones) as sesion:
            fila = sesion.scalar(
                select(ContratoORM).where(ContratoORM.id_vinculacion == id_vinculacion))
            return contrato_a_entidad(fila) if fila else None

    def historial(self, id_colaborador: int) -> List[Contrato]:
        """Contratos de un colaborador en el orden en que se generaron."""
        with transaccion(self._sesiones) as sesion:
            filas = sesion.scalars(
                select(ContratoORM).where(ContratoORM.id_colaborador == id_colaborador)
                .order_by(ContratoORM.id_contrato))
            return [contrato_a_entidad(fila) for fila in filas]

    def numeros_por_vinculacion(self) -> Dict[int, str]:
        """Número de contrato de cada vinculación que ya tiene contrato (para el corte).

        Una sola consulta, sin traer los PDF.
        """
        with transaccion(self._sesiones) as sesion:
            filas = sesion.execute(select(ContratoORM.id_vinculacion, ContratoORM.numero))
            return dict(filas.all())
