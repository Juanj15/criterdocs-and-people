"""Repositorio de cuentas de cobro (HU-04). En memoria, igual que los demás.

Cuida las dos reglas que en PostgreSQL son restricciones únicas: el consecutivo no se
repite para un colaborador y hay una sola cuenta por vinculación y periodo.
"""
import copy
from dataclasses import replace
from typing import Dict, List, Optional

from app.dominio.entidades import CuentaCobro, RegistroTrazabilidad
from app.persistencia.repositorio_colaborador import ErrorPersistencia
from app.persistencia.repositorio_trazabilidad import RepositorioTrazabilidadMemoria


class RepositorioCuentaCobroMemoria:
    """Guarda las cuentas de cobro generadas."""

    def __init__(self, trazabilidad: Optional[RepositorioTrazabilidadMemoria] = None) -> None:
        self._cuentas: Dict[int, CuentaCobro] = {}
        self._siguiente_id = 1
        self._trazabilidad = trazabilidad or RepositorioTrazabilidadMemoria()

    def guardar(self, cuenta: CuentaCobro,
                registro: Optional[RegistroTrazabilidad] = None) -> CuentaCobro:
        """Guarda una cuenta nueva y le asigna su id.

        Si llega un registro de trazabilidad, se guardan los dos o ninguno (BD-06): el
        registro va primero y, si falla, la cuenta no alcanza a guardarse.
        """
        for existente in self._cuentas.values():
            if (existente.id_colaborador, existente.consecutivo) == (
                    cuenta.id_colaborador, cuenta.consecutivo):
                raise ErrorPersistencia(
                    f"El colaborador ya tiene una cuenta con el consecutivo {cuenta.consecutivo}")
            if (existente.id_vinculacion, existente.periodo) == (
                    cuenta.id_vinculacion, cuenta.periodo):
                raise ErrorPersistencia(
                    f"La vinculación ya tiene una cuenta del periodo {cuenta.periodo}")
        if registro is not None:
            self._trazabilidad.registrar(replace(registro, id_documento=self._siguiente_id))
        guardada = copy.deepcopy(cuenta)
        guardada.id_cuenta = self._siguiente_id
        self._siguiente_id += 1
        self._cuentas[guardada.id_cuenta] = guardada
        return copy.deepcopy(guardada)

    def buscar_por_id(self, id_cuenta: int) -> Optional[CuentaCobro]:
        """Devuelve la cuenta o None."""
        encontrada = self._cuentas.get(id_cuenta)
        return copy.deepcopy(encontrada) if encontrada else None

    def periodo_procesado(self, periodo: str) -> bool:
        """Un periodo está procesado si ya existe al menos una cuenta con ese periodo (RN-04)."""
        return any(cuenta.periodo == periodo for cuenta in self._cuentas.values())

    def ultimos_consecutivos(self) -> Dict[int, int]:
        """Último consecutivo de cada colaborador que ya tiene cuentas (RN-03)."""
        ultimos: Dict[int, int] = {}
        for cuenta in self._cuentas.values():
            ultimos[cuenta.id_colaborador] = max(ultimos.get(cuenta.id_colaborador, 0),
                                                 cuenta.consecutivo)
        return ultimos

    def del_periodo(self, periodo: str) -> List[CuentaCobro]:
        """Cuentas de un periodo en el orden en que se generaron."""
        return [copy.deepcopy(c) for c in self._cuentas.values() if c.periodo == periodo]

    def del_colaborador(self, id_colaborador: int) -> List[CuentaCobro]:
        """Cuentas de un colaborador ordenadas por consecutivo."""
        return sorted((copy.deepcopy(c) for c in self._cuentas.values()
                       if c.id_colaborador == id_colaborador), key=lambda c: c.consecutivo)
