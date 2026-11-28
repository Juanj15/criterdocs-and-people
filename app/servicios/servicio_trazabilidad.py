"""HU-06: Registro de trazabilidad. Historial documental del colaborador (CDP-14).

El análisis de caminos está en docs/pruebas/HU-06.md: historial() tiene V(G) = 3 y el
método de apoyo estado_del_envio() también.
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Tuple

from app.dominio.entidades import (EstadoEnvio, EventoTrazabilidad, RegistroTrazabilidad, Rol,
                                   TipoDocumentoGenerado, Usuario)
from app.dominio.resultado import Resultado
from app.servicios.control_acceso import ControlAcceso

ACCESO_NO_AUTORIZADO = Resultado.error("ACCESO_NO_AUTORIZADO", "Acceso no autorizado")


@dataclass
class DocumentoTrazado:
    """Un documento generado (contrato o cuenta de cobro) con todos sus eventos, en orden."""
    tipo_documento: TipoDocumentoGenerado
    id_documento: int
    numero_documento: str
    fecha_generacion: datetime
    eventos: List[RegistroTrazabilidad] = field(default_factory=list)

    @property
    def estado_envio(self) -> EstadoEnvio:
        """Estado del envío por correo, deducido de los eventos (TR-03)."""
        return estado_del_envio(self.eventos)


def estado_del_envio(eventos: List[RegistroTrazabilidad]) -> EstadoEnvio:
    """El estado del envío no se guarda: sale del último evento de envío (TR-03)."""
    envios = [e for e in eventos if e.evento != EventoTrazabilidad.GENERADO]   # nodo 1
    if not envios:                                                             # nodo 2
        return EstadoEnvio.PENDIENTE                                           # E1
    if envios[-1].evento == EventoTrazabilidad.ENVIADO:                        # nodo 4
        return EstadoEnvio.ENVIADO                                             # E2
    return EstadoEnvio.ERROR                                                   # E3


def agrupar_por_documento(registros: List[RegistroTrazabilidad]) -> List[DocumentoTrazado]:
    """Junta los eventos de cada documento, en el orden en que apareció cada uno."""
    documentos: Dict[Tuple[TipoDocumentoGenerado, int], DocumentoTrazado] = {}
    for registro in registros:
        clave = (registro.tipo_documento, registro.id_documento)
        documento = documentos.setdefault(clave, DocumentoTrazado(
            registro.tipo_documento, registro.id_documento, registro.numero_documento,
            registro.fecha_hora))
        documento.eventos.append(registro)
    return list(documentos.values())


class ServicioTrazabilidad:
    """Consulta de la trazabilidad. Los registros los escriben los otros servicios."""

    def __init__(self, repo_colaboradores, repo_trazabilidad) -> None:
        self._colaboradores = repo_colaboradores
        self._trazabilidad = repo_trazabilidad
        self._control_acceso = ControlAcceso()

    def historial(self, id_colaborador: int, usuario: Usuario) -> Resultado:
        """Historial documental del colaborador (camino feliz H3)."""
        if not self._control_acceso.tiene_alguno(usuario, Rol.ADMINISTRATIVO,
                                                 Rol.DIRECCION):                # nodo 2
            return ACCESO_NO_AUTORIZADO                                         # H1

        if self._colaboradores.buscar_por_id(id_colaborador) is None:          # nodo 4
            return Resultado.error("COLABORADOR_NO_ENCONTRADO",
                                   "El colaborador no existe")                  # H2

        documentos = agrupar_por_documento(
            self._trazabilidad.del_colaborador(id_colaborador))                 # nodo 6
        return Resultado.ok("TRAZABILIDAD_CONSULTADA", "Historial documental",
                            documentos)                                         # H3
