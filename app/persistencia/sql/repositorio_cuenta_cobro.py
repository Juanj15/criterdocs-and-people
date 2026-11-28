"""Repositorio de cuentas de cobro en PostgreSQL, con la interfaz del de memoria."""
from typing import Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.sql.functions import max as maximo

from app.dominio.entidades import CuentaCobro, EstadoCuenta, RegistroTrazabilidad
from app.persistencia.sql.conexion import transaccion
from app.persistencia.sql.modelos import CuentaCobroORM
from app.persistencia.sql.repositorio_trazabilidad import registro_a_fila

CAMPOS = ("id_colaborador", "id_vinculacion", "consecutivo", "periodo", "proyecto", "dias",
          "valor", "pdf", "fecha_generacion")


def cuenta_a_entidad(fila: CuentaCobroORM) -> CuentaCobro:
    """Convierte la fila de `cuenta_cobro` en la entidad del dominio."""
    return CuentaCobro(estado=EstadoCuenta(fila.estado), id_cuenta=fila.id_cuenta,
                       **{campo: getattr(fila, campo) for campo in CAMPOS})


class RepositorioCuentaCobroSQL:
    """Guarda las cuentas de cobro generadas."""

    def __init__(self, sesiones: sessionmaker) -> None:
        self._sesiones = sesiones

    def guardar(self, cuenta: CuentaCobro,
                registro: Optional[RegistroTrazabilidad] = None) -> CuentaCobro:
        """Guarda una cuenta nueva y le asigna su id.

        Si llega un registro de trazabilidad, va en la misma transacción: se guardan los
        dos o ninguno (BD-06).
        """
        with transaccion(self._sesiones) as sesion:
            fila = CuentaCobroORM(estado=cuenta.estado.value,
                                  **{campo: getattr(cuenta, campo) for campo in CAMPOS})
            sesion.add(fila)
            sesion.flush()
            if registro is not None:
                sesion.add(registro_a_fila(registro, fila.id_cuenta))
                sesion.flush()
            return cuenta_a_entidad(fila)

    def buscar_por_id(self, id_cuenta: int) -> Optional[CuentaCobro]:
        """Devuelve la cuenta o None."""
        with transaccion(self._sesiones) as sesion:
            fila = sesion.get(CuentaCobroORM, id_cuenta)
            return cuenta_a_entidad(fila) if fila else None

    def periodo_procesado(self, periodo: str) -> bool:
        """Un periodo está procesado si ya existe al menos una cuenta con ese periodo (RN-04)."""
        with transaccion(self._sesiones) as sesion:
            return sesion.scalar(select(CuentaCobroORM.id_cuenta)
                                 .where(CuentaCobroORM.periodo == periodo).limit(1)) is not None

    def ultimos_consecutivos(self) -> Dict[int, int]:
        """Último consecutivo de cada colaborador que ya tiene cuentas, en una sola consulta."""
        with transaccion(self._sesiones) as sesion:
            filas = sesion.execute(
                select(CuentaCobroORM.id_colaborador, maximo(CuentaCobroORM.consecutivo))
                .group_by(CuentaCobroORM.id_colaborador))
            return dict(filas.all())

    def del_periodo(self, periodo: str) -> List[CuentaCobro]:
        """Cuentas de un periodo en el orden en que se generaron."""
        with transaccion(self._sesiones) as sesion:
            filas = sesion.scalars(select(CuentaCobroORM)
                                   .where(CuentaCobroORM.periodo == periodo)
                                   .order_by(CuentaCobroORM.id_cuenta))
            return [cuenta_a_entidad(fila) for fila in filas]

    def del_colaborador(self, id_colaborador: int) -> List[CuentaCobro]:
        """Cuentas de un colaborador ordenadas por consecutivo."""
        with transaccion(self._sesiones) as sesion:
            filas = sesion.scalars(select(CuentaCobroORM)
                                   .where(CuentaCobroORM.id_colaborador == id_colaborador)
                                   .order_by(CuentaCobroORM.consecutivo))
            return [cuenta_a_entidad(fila) for fila in filas]
