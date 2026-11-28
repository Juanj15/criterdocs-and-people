"""Modelos ORM: las tablas de PostgreSQL (BD-03, BD-05).

Las tablas las crean las migraciones de Alembic (carpeta `migraciones/`); una prueba
de integración revisa que estos modelos y las migraciones digan lo mismo.
"""
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import (CheckConstraint, Date, DateTime, ForeignKey, Index, LargeBinary,
                        MetaData, Numeric, String, Text, UniqueConstraint, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Nombres fijos para las restricciones, así las migraciones y los modelos coinciden.
NOMBRES = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
}
FORMAS_PAGO = "forma_pago IN ('HONORARIO_MENSUAL', 'VALOR_TOTAL_DIVIDIDO')"


class Base(DeclarativeBase):
    """Base de todos los modelos."""
    metadata = MetaData(naming_convention=NOMBRES)


class ColaboradorORM(Base):
    """Tabla `colaborador`: datos personales y bancarios."""
    __tablename__ = "colaborador"
    __table_args__ = (CheckConstraint("estado IN ('ACTIVO', 'INACTIVO')", name="estado"),)

    id_colaborador: Mapped[int] = mapped_column(primary_key=True)
    nombre_completo: Mapped[str] = mapped_column(Text)
    numero_documento: Mapped[str] = mapped_column(Text, unique=True)
    correo: Mapped[str] = mapped_column(Text)
    banco: Mapped[str] = mapped_column(Text)
    numero_cuenta: Mapped[str] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(10))

    vinculaciones: Mapped[List["VinculacionORM"]] = relationship(
        order_by="VinculacionORM.id_vinculacion", cascade="all, delete-orphan")
    documentos: Mapped[List["DocumentoSoporteORM"]] = relationship(
        order_by="DocumentoSoporteORM.id_documento", cascade="all, delete-orphan")


class VinculacionORM(Base):
    """Tabla `vinculacion`: un proyecto del colaborador."""
    __tablename__ = "vinculacion"
    __table_args__ = (CheckConstraint(FORMAS_PAGO, name="forma_pago"),)

    id_vinculacion: Mapped[int] = mapped_column(primary_key=True)
    id_colaborador: Mapped[int] = mapped_column(ForeignKey("colaborador.id_colaborador"),
                                                index=True)
    proyecto: Mapped[str] = mapped_column(Text)
    cargo: Mapped[str] = mapped_column(Text)
    fecha_inicio: Mapped[date] = mapped_column(Date)
    fecha_fin: Mapped[date] = mapped_column(Date)
    forma_pago: Mapped[str] = mapped_column(String(30))
    valor_mensual: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    valor_total: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    numero_meses: Mapped[Optional[int]]


class DocumentoSoporteORM(Base):
    """Tabla `documento_soporte`: un PDF de cada tipo por colaborador."""
    __tablename__ = "documento_soporte"
    __table_args__ = (
        UniqueConstraint("id_colaborador", "tipo"),
        CheckConstraint(
            "tipo IN ('CEDULA', 'CERTIFICACION_BANCARIA', 'RUT', 'HOJA_DE_VIDA')", name="tipo"),
    )

    id_documento: Mapped[int] = mapped_column(primary_key=True)
    id_colaborador: Mapped[int] = mapped_column(ForeignKey("colaborador.id_colaborador"))
    tipo: Mapped[str] = mapped_column(String(30))
    nombre_archivo: Mapped[str] = mapped_column(Text)
    contenido: Mapped[bytes] = mapped_column(LargeBinary)
    fecha_carga: Mapped[date] = mapped_column(Date)


class PlantillaContratoORM(Base):
    """Tabla `plantilla_contrato`: una plantilla vigente por forma de pago."""
    __tablename__ = "plantilla_contrato"
    __table_args__ = (
        CheckConstraint(FORMAS_PAGO, name="forma_pago"),
        Index("uq_plantilla_contrato_vigente", "forma_pago", unique=True,
              postgresql_where=text("vigente")),
    )

    id_plantilla: Mapped[int] = mapped_column(primary_key=True)
    forma_pago: Mapped[str] = mapped_column(String(30))
    titulo: Mapped[str] = mapped_column(Text)
    clausulas: Mapped[List[str]] = mapped_column(JSONB)
    vigente: Mapped[bool]


class ContratoORM(Base):
    """Tabla `contrato`: un contrato por vinculación, con su PDF."""
    __tablename__ = "contrato"
    __table_args__ = (CheckConstraint(FORMAS_PAGO, name="forma_pago"),)

    id_contrato: Mapped[int] = mapped_column(primary_key=True)
    id_colaborador: Mapped[int] = mapped_column(ForeignKey("colaborador.id_colaborador"),
                                                index=True)
    id_vinculacion: Mapped[int] = mapped_column(ForeignKey("vinculacion.id_vinculacion"),
                                                unique=True)
    numero: Mapped[str] = mapped_column(String(30), unique=True)
    proyecto: Mapped[str] = mapped_column(Text)
    forma_pago: Mapped[str] = mapped_column(String(30))
    pdf: Mapped[bytes] = mapped_column(LargeBinary)
    fecha_generacion: Mapped[date] = mapped_column(Date)


class CuentaCobroORM(Base):
    """Tabla `cuenta_cobro`: una cuenta por vinculación y periodo, numerada por colaborador."""
    __tablename__ = "cuenta_cobro"
    __table_args__ = (
        UniqueConstraint("id_colaborador", "consecutivo"),
        UniqueConstraint("id_vinculacion", "periodo"),
        CheckConstraint("estado IN ('GENERADA', 'DEVUELTA', 'APROBADA', 'PAGADA')",
                        name="estado"),
    )

    id_cuenta: Mapped[int] = mapped_column(primary_key=True)
    id_colaborador: Mapped[int] = mapped_column(ForeignKey("colaborador.id_colaborador"))
    id_vinculacion: Mapped[int] = mapped_column(ForeignKey("vinculacion.id_vinculacion"))
    consecutivo: Mapped[int]
    periodo: Mapped[str] = mapped_column(String(7), index=True)
    proyecto: Mapped[str] = mapped_column(Text)
    dias: Mapped[int]
    valor: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    estado: Mapped[str] = mapped_column(String(10))
    pdf: Mapped[bytes] = mapped_column(LargeBinary)
    fecha_generacion: Mapped[date] = mapped_column(Date)


class RegistroTrazabilidadORM(Base):
    """Tabla `registro_trazabilidad`: solo inserción; un trigger rechaza UPDATE y DELETE."""
    __tablename__ = "registro_trazabilidad"
    __table_args__ = (
        CheckConstraint("tipo_documento IN ('CONTRATO', 'CUENTA_COBRO')", name="tipo_documento"),
        CheckConstraint("evento IN ('GENERADO', 'ENVIADO', 'ENVIO_FALLIDO')", name="evento"),
        Index("ix_registro_trazabilidad_tipo_documento_id_documento", "tipo_documento",
              "id_documento"),
    )

    id_registro: Mapped[int] = mapped_column(primary_key=True)
    id_colaborador: Mapped[int] = mapped_column(ForeignKey("colaborador.id_colaborador"),
                                                index=True)
    tipo_documento: Mapped[str] = mapped_column(String(15))
    id_documento: Mapped[int]
    numero_documento: Mapped[str] = mapped_column(Text)
    evento: Mapped[str] = mapped_column(String(15))
    detalle: Mapped[str] = mapped_column(Text)
    fecha_hora: Mapped[datetime] = mapped_column(DateTime)
    usuario: Mapped[str] = mapped_column(String(20))
