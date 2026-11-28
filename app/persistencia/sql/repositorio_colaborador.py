"""Repositorio de colaboradores en PostgreSQL.

Tiene la misma interfaz pública que RepositorioColaboradorMemoria (BD-04): el
servicio no sabe cuál de los dos está usando.
"""
from typing import List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import selectinload, sessionmaker
from sqlalchemy.sql.functions import count

from app.dominio.entidades import (Colaborador, DocumentoSoporte, EstadoColaborador, FormaPago,
                                   TipoDocumento, Vinculacion)
from app.persistencia.repositorio_colaborador import ErrorPersistencia
from app.persistencia.sql.conexion import transaccion
from app.persistencia.sql.modelos import ColaboradorORM, DocumentoSoporteORM, VinculacionORM

CAMPOS_COLABORADOR = ("nombre_completo", "numero_documento", "correo", "banco", "numero_cuenta")
CAMPOS_VINCULACION = ("proyecto", "cargo", "fecha_inicio", "fecha_fin", "valor_mensual",
                      "valor_total", "numero_meses")


def vinculacion_a_entidad(fila: VinculacionORM) -> Vinculacion:
    """Convierte la fila de la tabla `vinculacion` en la entidad del dominio."""
    return Vinculacion(forma_pago=FormaPago(fila.forma_pago),
                       id_vinculacion=fila.id_vinculacion,
                       **{campo: getattr(fila, campo) for campo in CAMPOS_VINCULACION})


def colaborador_a_entidad(fila: ColaboradorORM, con_documentos: bool = True) -> Colaborador:
    """Convierte la fila de `colaborador`, con sus proyectos y documentos, en la entidad.

    Sin documentos no se consulta la tabla `documento_soporte` (ni se traen los PDF).
    """
    documentos = fila.documentos if con_documentos else []
    return Colaborador(
        estado=EstadoColaborador(fila.estado),
        id_colaborador=fila.id_colaborador,
        vinculaciones=[vinculacion_a_entidad(v) for v in fila.vinculaciones],
        documentos={TipoDocumento(d.tipo): DocumentoSoporte(
            TipoDocumento(d.tipo), d.nombre_archivo, d.contenido, d.fecha_carga)
                    for d in documentos},
        **{campo: getattr(fila, campo) for campo in CAMPOS_COLABORADOR})


class RepositorioColaboradorSQL:
    """Guarda cada colaborador con sus vinculaciones y documentos en una sola transacción."""

    def __init__(self, sesiones: sessionmaker) -> None:
        self._sesiones = sesiones

    def existe_documento(self, numero_documento: str,
                         excluir_id: Optional[int] = None) -> bool:
        """Indica si ya hay un colaborador con esa cédula (sin contar a excluir_id)."""
        consulta = select(count()).select_from(ColaboradorORM).where(
            ColaboradorORM.numero_documento == numero_documento)
        if excluir_id is not None:
            consulta = consulta.where(ColaboradorORM.id_colaborador != excluir_id)
        with transaccion(self._sesiones) as sesion:
            return sesion.scalar(consulta) > 0

    def guardar(self, colaborador: Colaborador) -> Colaborador:
        """Guarda un colaborador nuevo o actualiza uno existente."""
        with transaccion(self._sesiones) as sesion:
            if colaborador.id_colaborador is None:
                fila = ColaboradorORM()
                sesion.add(fila)
            else:
                fila = sesion.get(ColaboradorORM, colaborador.id_colaborador)
                if fila is None:
                    raise ErrorPersistencia(
                        f"No existe el colaborador {colaborador.id_colaborador}")
            for campo in CAMPOS_COLABORADOR:
                setattr(fila, campo, getattr(colaborador, campo))
            fila.estado = colaborador.estado.value
            self._copiar_vinculaciones(colaborador, fila)
            self._copiar_documentos(colaborador, fila)
            sesion.flush()
            return colaborador_a_entidad(fila)

    def buscar_por_id(self, id_colaborador: int) -> Optional[Colaborador]:
        """Devuelve el colaborador o None si no existe."""
        with transaccion(self._sesiones) as sesion:
            fila = sesion.get(ColaboradorORM, id_colaborador)
            return colaborador_a_entidad(fila) if fila else None

    def contar(self) -> int:
        """Cantidad de colaboradores guardados (útil en pruebas)."""
        with transaccion(self._sesiones) as sesion:
            return sesion.scalar(select(count()).select_from(ColaboradorORM))

    def vinculaciones_con_colaborador(self) -> List[Tuple[Colaborador, Vinculacion]]:
        """Cada vinculación con su colaborador, para el corte de cuentas de cobro (HU-04).

        Son dos consultas fijas (colaboradores y vinculaciones), sin importar cuántos
        haya, y no se traen los documentos de soporte (RNF-07).
        """
        consulta = (select(ColaboradorORM).options(selectinload(ColaboradorORM.vinculaciones))
                    .order_by(ColaboradorORM.id_colaborador))
        with transaccion(self._sesiones) as sesion:
            pares = []
            for fila in sesion.scalars(consulta):
                colaborador = colaborador_a_entidad(fila, con_documentos=False)
                pares.extend((colaborador, vinculacion)
                             for vinculacion in colaborador.vinculaciones)
            return pares

    @staticmethod
    def _copiar_vinculaciones(colaborador: Colaborador, fila: ColaboradorORM) -> None:
        """Actualiza los proyectos que ya tienen id y agrega los nuevos."""
        guardadas = {v.id_vinculacion: v for v in fila.vinculaciones}
        for vinculacion in colaborador.vinculaciones:
            destino = guardadas.get(vinculacion.id_vinculacion)
            if destino is None:
                destino = VinculacionORM()
                fila.vinculaciones.append(destino)
            for campo in CAMPOS_VINCULACION:
                setattr(destino, campo, getattr(vinculacion, campo))
            destino.forma_pago = vinculacion.forma_pago.value

    @staticmethod
    def _copiar_documentos(colaborador: Colaborador, fila: ColaboradorORM) -> None:
        """Un documento por tipo: cargar otra vez el mismo tipo lo reemplaza."""
        guardados = {d.tipo: d for d in fila.documentos}
        for tipo, documento in colaborador.documentos.items():
            destino = guardados.get(tipo.value)
            if destino is None:
                destino = DocumentoSoporteORM(tipo=tipo.value)
                fila.documentos.append(destino)
            destino.nombre_archivo = documento.nombre_archivo
            destino.contenido = documento.contenido
            destino.fecha_carga = documento.fecha_carga
