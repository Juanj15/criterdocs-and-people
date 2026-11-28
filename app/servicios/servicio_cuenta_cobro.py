"""HU-04: Generación de cuentas de cobro (CDP-12).

El orden de las decisiones de generar_cuentas_del_periodo() sigue el grafo de flujo de
la RTF3 (Figura 7): periodo ya procesado (nodo 2) -> ciclo sobre las vinculaciones (5)
-> colaborador activo (6) -> vinculación vigente y con contrato (7) -> generar y guardar
la cuenta dentro de try (8-9-10) -> ¿hubo habilitadas? (13).
El análisis de caminos está en docs/pruebas/HU-04.md.
"""
import logging
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, List

from app.dominio.entidades import (USUARIO_SISTEMA, Colaborador, CuentaCobro,
                                   EventoTrazabilidad, FormaPago, RegistroTrazabilidad, Rol,
                                   TipoDocumentoGenerado, Usuario, Vinculacion)
from app.dominio.periodo import fecha_de_corte, limites_del_mes
from app.dominio.resultado import Resultado
from app.persistencia.repositorio_colaborador import ErrorPersistencia
from app.servicios.control_acceso import ControlAcceso
from app.servicios.formato import fecha, pesos
from app.servicios.generador_pdf import ErrorGeneracionPDF, GeneradorPDF

logger = logging.getLogger(__name__)

ACCESO_NO_AUTORIZADO = Resultado.error("ACCESO_NO_AUTORIZADO", "Acceso no autorizado")
DIAS_DEL_MES = 30   # el mes se cuenta de 30 días, como en las cuentas de cobro de Critertec
PESO = Decimal("1")
FORMAS_DE_PAGO = {FormaPago.HONORARIO_MENSUAL: "Honorario mensual",
                  FormaPago.VALOR_TOTAL_DIVIDIDO: "Valor total dividido"}
# Lo que ve el usuario en la fila con error, según lo que falló dentro del try.
MOTIVOS = {ErrorGeneracionPDF: "No se pudo generar el PDF de la cuenta",
           ErrorPersistencia: "No se pudo guardar la cuenta"}


@dataclass
class ErrorCorte:
    """Vinculación habilitada cuya cuenta no se pudo generar."""
    colaborador: str
    proyecto: str
    motivo: str


@dataclass
class ResumenCorte:
    """Cuentas de un periodo (o de un colaborador), con los errores del corte si los hubo."""
    periodo: str
    generadas: List[CuentaCobro] = field(default_factory=list)
    errores: List[ErrorCorte] = field(default_factory=list)
    mensaje: str = ""
    colaboradores: Dict[int, str] = field(default_factory=dict)   # id -> nombre, para la tabla


def esta_vigente(vinculacion: Vinculacion, periodo: str) -> bool:
    """True si la vinculación toca el mes: inicia antes de que termine y termina después de
    que empiece (RN-01)."""
    primer_dia, ultimo_dia = limites_del_mes(periodo)
    return vinculacion.fecha_inicio <= ultimo_dia and vinculacion.fecha_fin >= primer_dia


def dias_cobrados(vinculacion: Vinculacion, periodo: str) -> int:
    """Días que se cobran en el mes (RN-07).

    El día 31 cuenta como 30, y terminar el último día del mes (30, 31, 28 o 29)
    cuenta como día 30.
    """
    primer_dia, ultimo_dia = limites_del_mes(periodo)
    inicio = min(max(vinculacion.fecha_inicio, primer_dia).day, DIAS_DEL_MES)
    termina_antes = vinculacion.fecha_fin < ultimo_dia
    fin = min(vinculacion.fecha_fin.day, DIAS_DEL_MES) if termina_antes else DIAS_DEL_MES
    return fin - inicio + 1


def valor_del_periodo(vinculacion: Vinculacion, periodo: str) -> Decimal:
    """Valor de la cuenta de cobro del periodo, en pesos sin centavos (RN-06)."""
    if vinculacion.forma_pago == FormaPago.HONORARIO_MENSUAL:           # nodo 2
        base = vinculacion.valor_mensual                                # nodo 3
    else:
        base = vinculacion.valor_total / vinculacion.numero_meses       # nodo 4

    dias = dias_cobrados(vinculacion, periodo)
    if dias < DIAS_DEL_MES:                                             # nodo 5
        proporcional = base / DIAS_DEL_MES * dias
        return proporcional.quantize(PESO, rounding=ROUND_HALF_UP)      # nodo 6 (V3 y V3b)
    return base.quantize(PESO, rounding=ROUND_HALF_UP)                  # nodo 7 (V1 y V2)


def nueva_cuenta(colaborador: Colaborador, vinculacion: Vinculacion, periodo: str,
                 consecutivo: int) -> CuentaCobro:
    """Cuenta del periodo con sus días y su valor; todavía sin PDF y sin guardar."""
    return CuentaCobro(
        id_colaborador=colaborador.id_colaborador, id_vinculacion=vinculacion.id_vinculacion,
        consecutivo=consecutivo, periodo=periodo, proyecto=vinculacion.proyecto,
        dias=dias_cobrados(vinculacion, periodo), valor=valor_del_periodo(vinculacion, periodo),
        pdf=b"", fecha_generacion=date.today())


def parrafos_de_la_cuenta(cuenta: CuentaCobro, colaborador: Colaborador,
                          vinculacion: Vinculacion, numero_contrato: str) -> List[str]:
    """Texto del PDF de la cuenta de cobro."""
    return [
        f"Medellín, {fecha(cuenta.fecha_generacion)}",
        f"CRITERTEC debe a {colaborador.nombre_completo}, C.C. {colaborador.numero_documento}",
        f"La suma de ${pesos(cuenta.valor)} por {cuenta.dias} días de servicios como "
        f"{vinculacion.cargo} en el proyecto {vinculacion.proyecto}.",
        f"Periodo {cuenta.periodo}, con corte el {fecha(fecha_de_corte(cuenta.periodo))}, "
        f"según el contrato {numero_contrato}.",
        f"Forma de pago: {FORMAS_DE_PAGO[vinculacion.forma_pago]}.",
        f"Favor consignar en {colaborador.banco}, cuenta n.° {colaborador.numero_cuenta}.",
        "Firma del contratista: ______________________________",
    ]


def registro_de_la_cuenta(cuenta: CuentaCobro) -> RegistroTrazabilidad:
    """Evento GENERADO de la cuenta; el corte lo hace el sistema, no una persona (HU-06)."""
    return RegistroTrazabilidad(
        cuenta.id_colaborador, TipoDocumentoGenerado.CUENTA_COBRO, str(cuenta.consecutivo),
        EventoTrazabilidad.GENERADO, USUARIO_SISTEMA,
        f"Cuenta de cobro del periodo {cuenta.periodo} generada")


def mensaje_del_corte(generadas: int, errores: int) -> str:
    """"1 cuenta generada", "3 cuentas generadas", "2 cuentas generadas y 1 con error"."""
    mensaje = "1 cuenta generada" if generadas == 1 else f"{generadas} cuentas generadas"
    return f"{mensaje} y {errores} con error" if errores else mensaje


class ServicioCuentaCobro:
    """Genera las cuentas de cobro de un periodo y permite consultarlas."""

    def __init__(self, repo_colaboradores, repo_contratos, repo_cuentas,
                 generador: GeneradorPDF = None) -> None:
        self._colaboradores = repo_colaboradores
        self._contratos = repo_contratos
        self._cuentas = repo_cuentas
        self._generador = generador or GeneradorPDF()
        self._control_acceso = ControlAcceso()

    def generar_corte(self, periodo: str, usuario: Usuario) -> Resultado:
        """Botón "Generar cuentas del corte": revisa el rol y delega en el método del sistema."""
        if not self._control_acceso.tiene_rol(usuario, Rol.ADMINISTRATIVO):     # nodo 2
            return ACCESO_NO_AUTORIZADO                                         # G1
        return self.generar_cuentas_del_periodo(periodo)                        # G2

    def generar_cuentas_del_periodo(self, periodo: str) -> Resultado:
        """Método del sistema: una cuenta por cada vinculación habilitada (caminos C6 y C7)."""
        if self._cuentas.periodo_procesado(periodo):                            # nodo 2
            return Resultado.error("PERIODO_YA_PROCESADO",
                                   f"El periodo {periodo} ya fue procesado")     # C1

        contratos = self._contratos.numeros_por_vinculacion()                   # nodo 4
        consecutivos = self._cuentas.ultimos_consecutivos()
        vinculaciones = self._colaboradores.vinculaciones_con_colaborador()
        resumen = ResumenCorte(periodo)
        for colaborador, vinculacion in vinculaciones:                          # nodo 5
            if not colaborador.esta_activo():                                   # nodo 6
                continue                                                        # C3
            if not (esta_vigente(vinculacion, periodo)
                    and vinculacion.id_vinculacion in contratos):               # nodo 7
                continue                                                        # C4
            try:                                                                # nodos 8-9
                consecutivo = consecutivos.get(colaborador.id_colaborador, 0) + 1
                cuenta = nueva_cuenta(colaborador, vinculacion, periodo, consecutivo)
                cuenta.pdf = self._generador.generar(
                    f"CUENTA DE COBRO N.° {consecutivo}",
                    parrafos_de_la_cuenta(cuenta, colaborador, vinculacion,
                                          contratos[vinculacion.id_vinculacion]))
                cuenta = self._cuentas.guardar(cuenta, registro_de_la_cuenta(cuenta))
            except (ErrorGeneracionPDF, ErrorPersistencia) as error:            # nodo 10
                logger.error("No se pudo generar la cuenta de %s en %s (%s): %s",
                             colaborador.nombre_completo, vinculacion.proyecto, periodo, error)
                resumen.errores.append(ErrorCorte(                              # nodo 11 (C5)
                    colaborador.nombre_completo, vinculacion.proyecto, MOTIVOS[type(error)]))
            else:
                consecutivos[colaborador.id_colaborador] = consecutivo          # nodo 12
                resumen.generadas.append(cuenta)
                resumen.colaboradores[colaborador.id_colaborador] = colaborador.nombre_completo

        if not resumen.generadas and not resumen.errores:                       # nodo 13
            return Resultado.error("SIN_VINCULACIONES_HABILITADAS",
                                   "No hay vinculaciones habilitadas para el periodo")  # C2
        resumen.mensaje = mensaje_del_corte(len(resumen.generadas), len(resumen.errores))
        return Resultado.ok("CORTE_PROCESADO", resumen.mensaje, resumen)        # C6 y C7

    def consultar_periodo(self, periodo: str, usuario: Usuario) -> Resultado:
        """Cuentas de un periodo. Las pueden ver el auxiliar y la dirección."""
        if not self._control_acceso.tiene_alguno(usuario, Rol.ADMINISTRATIVO, Rol.DIRECCION):
            return ACCESO_NO_AUTORIZADO
        nombres = {colaborador.id_colaborador: colaborador.nombre_completo
                   for colaborador, _ in self._colaboradores.vinculaciones_con_colaborador()}
        return Resultado.ok("CUENTAS_DEL_PERIODO", "Cuentas del periodo", ResumenCorte(
            periodo, generadas=self._cuentas.del_periodo(periodo), colaboradores=nombres))

    def del_colaborador(self, id_colaborador: int, usuario: Usuario) -> Resultado:
        """Cuentas de un colaborador, de la primera a la última."""
        if not self._control_acceso.tiene_alguno(usuario, Rol.ADMINISTRATIVO, Rol.DIRECCION):
            return ACCESO_NO_AUTORIZADO
        colaborador = self._colaboradores.buscar_por_id(id_colaborador)
        if colaborador is None:
            return Resultado.error("COLABORADOR_NO_ENCONTRADO", "El colaborador no existe")
        return Resultado.ok("CUENTAS_DEL_COLABORADOR", "Cuentas del colaborador", ResumenCorte(
            "", generadas=self._cuentas.del_colaborador(id_colaborador),
            colaboradores={id_colaborador: colaborador.nombre_completo}))

    def descargar(self, id_cuenta: int, usuario: Usuario) -> Resultado:
        """Devuelve la cuenta con su PDF."""
        if not self._control_acceso.tiene_alguno(usuario, Rol.ADMINISTRATIVO, Rol.DIRECCION):
            return ACCESO_NO_AUTORIZADO
        cuenta = self._cuentas.buscar_por_id(id_cuenta)
        if cuenta is None:
            return Resultado.error("CUENTA_NO_ENCONTRADA", "La cuenta de cobro no existe")
        return Resultado.ok("CUENTA_ENCONTRADA", "Cuenta de cobro encontrada", cuenta)
