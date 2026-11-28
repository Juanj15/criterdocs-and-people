"""HU-05: Envío de documentos por correo (CDP-13).

enviar() es el método del sistema: lo llama la API después de generar un contrato o las
cuentas de un corte, fuera de ServicioContrato y de generar_cuentas_del_periodo(), para
no cambiar los grafos de la RTF3. reenviar() es el del botón del historial documental.
El análisis de caminos está en docs/pruebas/HU-05.md.
"""
import logging
from dataclasses import dataclass
from typing import Iterable

from app.dominio.entidades import (EstadoEnvio, EventoTrazabilidad, RegistroTrazabilidad, Rol,
                                   TipoDocumentoGenerado, Usuario)
from app.dominio.resultado import Resultado
from app.persistencia.repositorios import Repositorios
from app.servicios.control_acceso import ControlAcceso
from app.servicios.enviador_correo import EnviadorCorreo, ErrorEnvioCorreo
from app.servicios.plantillas_correo import correo_de_la_cuenta, correo_del_contrato
from app.servicios.servicio_trazabilidad import estado_del_envio

logger = logging.getLogger(__name__)

ACCESO_NO_AUTORIZADO = Resultado.error("ACCESO_NO_AUTORIZADO", "Acceso no autorizado")
NO_ENCONTRADO = Resultado.error("DOCUMENTO_NO_ENCONTRADO", "El documento no existe")
# Por tipo de documento: la plantilla del correo y el número que va en la trazabilidad.
PLANTILLAS = {TipoDocumentoGenerado.CONTRATO: correo_del_contrato,
              TipoDocumentoGenerado.CUENTA_COBRO: correo_de_la_cuenta}
NUMEROS = {TipoDocumentoGenerado.CONTRATO: lambda contrato: contrato.numero,
           TipoDocumentoGenerado.CUENTA_COBRO: lambda cuenta: str(cuenta.consecutivo)}


@dataclass
class ResumenEnvios:
    """Cuántos correos de un grupo de documentos salieron y cuántos fallaron."""
    enviados: int = 0
    fallidos: int = 0


class ServicioEnvio:
    """Envía por correo los documentos generados y deja el resultado en la trazabilidad."""

    def __init__(self, repositorios: Repositorios, enviador: EnviadorCorreo) -> None:
        self._colaboradores = repositorios.colaboradores
        self._trazabilidad = repositorios.trazabilidad
        self._documentos = {TipoDocumentoGenerado.CONTRATO: repositorios.contratos,
                            TipoDocumentoGenerado.CUENTA_COBRO: repositorios.cuentas}
        self._enviador = enviador
        self._control_acceso = ControlAcceso()

    def enviar(self, tipo: TipoDocumentoGenerado, id_documento: int, usuario: str) -> Resultado:
        """Envía el documento al correo actual del colaborador (camino feliz S3).

        `usuario` es lo que queda en la trazabilidad: el rol de quien lo disparó o SISTEMA.
        """
        documento = self._documentos[tipo].buscar_por_id(id_documento)
        if documento is None:                                                   # nodo 2
            return NO_ENCONTRADO                                                # S1

        colaborador = self._colaboradores.buscar_por_id(documento.id_colaborador)
        registro = RegistroTrazabilidad(
            documento.id_colaborador, tipo, NUMEROS[tipo](documento),
            EventoTrazabilidad.ENVIADO, usuario, f"Enviado a {colaborador.correo}",
            id_documento=id_documento)
        try:                                                                    # nodo 4
            self._enviador.enviar(PLANTILLAS[tipo](colaborador, documento))
        except ErrorEnvioCorreo as error:                                       # nodo 5
            logger.error("No se pudo enviar el %s %s a %s: %s", tipo.value,
                         registro.numero_documento, colaborador.correo, error)
            registro.evento, registro.detalle = EventoTrazabilidad.ENVIO_FALLIDO, str(error)
            self._trazabilidad.registrar(registro)
            return Resultado.error("ENVIO_FALLIDO", "No se pudo enviar el correo",
                                   [str(error)])                                # S2

        self._trazabilidad.registrar(registro)
        return Resultado.ok("DOCUMENTO_ENVIADO",
                            f"Documento enviado a {colaborador.correo}")        # S3

    def reenviar(self, tipo: TipoDocumentoGenerado, id_documento: int,
                 usuario: Usuario) -> Resultado:
        """Reenvío manual: solo si el último intento de envío falló (camino R4)."""
        if not self._control_acceso.tiene_rol(usuario, Rol.ADMINISTRATIVO):     # nodo 2
            return ACCESO_NO_AUTORIZADO                                         # R1

        if self._documentos[tipo].buscar_por_id(id_documento) is None:         # nodo 4
            return NO_ENCONTRADO                                                # R2

        eventos = self._trazabilidad.del_documento(tipo, id_documento)
        if estado_del_envio(eventos) != EstadoEnvio.ERROR:                      # nodo 6
            return Resultado.error("ENVIO_NO_REQUERIDO",
                                   "El documento ya fue enviado")               # R3

        return self.enviar(tipo, id_documento, usuario.rol.value)               # R4

    def enviar_varios(self, tipo: TipoDocumentoGenerado, ids: Iterable[int],
                      usuario: str) -> ResumenEnvios:
        """Envía varios documentos (las cuentas de un corte): uno que falla no frena los demás."""
        resumen = ResumenEnvios()
        for id_documento in ids:                                                # nodo 2
            enviado = self.enviar(tipo, id_documento, usuario).exito            # nodo 3
            resumen.enviados += enviado
            resumen.fallidos += not enviado
        return resumen                                                          # nodo 4
