"""Repositorio de trazabilidad (HU-06). En memoria.

El registro solo se inserta (RF-16): no hay métodos para actualizar ni para borrar.
"""
import copy
from typing import List

from app.dominio.entidades import RegistroTrazabilidad, TipoDocumentoGenerado


class RepositorioTrazabilidadMemoria:
    """Guarda, en orden, los eventos de los documentos generados."""

    def __init__(self) -> None:
        self._registros: List[RegistroTrazabilidad] = []

    def registrar(self, registro: RegistroTrazabilidad) -> RegistroTrazabilidad:
        """Agrega un registro nuevo y le asigna su id."""
        guardado = copy.deepcopy(registro)
        guardado.id_registro = len(self._registros) + 1
        self._registros.append(guardado)
        return copy.deepcopy(guardado)

    def del_colaborador(self, id_colaborador: int) -> List[RegistroTrazabilidad]:
        """Registros de un colaborador en el orden en que ocurrieron."""
        return [copy.deepcopy(r) for r in self._registros if r.id_colaborador == id_colaborador]

    def del_documento(self, tipo_documento: TipoDocumentoGenerado,
                      id_documento: int) -> List[RegistroTrazabilidad]:
        """Eventos de un documento (un contrato o una cuenta de cobro), en orden."""
        return [copy.deepcopy(r) for r in self._registros
                if (r.tipo_documento, r.id_documento) == (tipo_documento, id_documento)]
