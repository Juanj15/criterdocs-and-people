"""Repositorio de trazabilidad en PostgreSQL.

El registro solo se inserta (RF-16): no hay métodos para actualizar ni para borrar, y
además un trigger de la tabla rechaza UPDATE y DELETE.
"""
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.dominio.entidades import (EventoTrazabilidad, RegistroTrazabilidad,
                                   TipoDocumentoGenerado)
from app.persistencia.sql.conexion import transaccion
from app.persistencia.sql.modelos import RegistroTrazabilidadORM

CAMPOS = ("id_colaborador", "id_documento", "numero_documento", "detalle", "fecha_hora",
          "usuario")


def registro_a_fila(registro: RegistroTrazabilidad,
                    id_documento: Optional[int] = None) -> RegistroTrazabilidadORM:
    """Fila nueva de `registro_trazabilidad`.

    Los repositorios de contratos y de cuentas la agregan en la misma transacción en la
    que guardan el documento, con el id que la base le acaba de asignar (BD-06).
    """
    fila = RegistroTrazabilidadORM(
        tipo_documento=registro.tipo_documento.value, evento=registro.evento.value,
        **{campo: getattr(registro, campo) for campo in CAMPOS})
    if id_documento is not None:
        fila.id_documento = id_documento
    return fila


def registro_a_entidad(fila: RegistroTrazabilidadORM) -> RegistroTrazabilidad:
    """Convierte la fila de `registro_trazabilidad` en la entidad del dominio."""
    return RegistroTrazabilidad(
        tipo_documento=TipoDocumentoGenerado(fila.tipo_documento),
        evento=EventoTrazabilidad(fila.evento), id_registro=fila.id_registro,
        **{campo: getattr(fila, campo) for campo in CAMPOS})


class RepositorioTrazabilidadSQL:
    """Guarda, en orden, los eventos de los documentos generados."""

    def __init__(self, sesiones: sessionmaker) -> None:
        self._sesiones = sesiones

    def registrar(self, registro: RegistroTrazabilidad) -> RegistroTrazabilidad:
        """Agrega un registro nuevo y le asigna su id."""
        with transaccion(self._sesiones) as sesion:
            fila = registro_a_fila(registro)
            sesion.add(fila)
            sesion.flush()
            return registro_a_entidad(fila)

    def del_colaborador(self, id_colaborador: int) -> List[RegistroTrazabilidad]:
        """Registros de un colaborador en el orden en que ocurrieron."""
        with transaccion(self._sesiones) as sesion:
            filas = sesion.scalars(
                select(RegistroTrazabilidadORM)
                .where(RegistroTrazabilidadORM.id_colaborador == id_colaborador)
                .order_by(RegistroTrazabilidadORM.id_registro))
            return [registro_a_entidad(fila) for fila in filas]

    def del_documento(self, tipo_documento: TipoDocumentoGenerado,
                      id_documento: int) -> List[RegistroTrazabilidad]:
        """Eventos de un documento (un contrato o una cuenta de cobro), en orden."""
        with transaccion(self._sesiones) as sesion:
            filas = sesion.scalars(
                select(RegistroTrazabilidadORM)
                .where(RegistroTrazabilidadORM.tipo_documento == tipo_documento.value,
                       RegistroTrazabilidadORM.id_documento == id_documento)
                .order_by(RegistroTrazabilidadORM.id_registro))
            return [registro_a_entidad(fila) for fila in filas]
