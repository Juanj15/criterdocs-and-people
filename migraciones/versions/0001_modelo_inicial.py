"""Modelo inicial: colaboradores, vinculaciones, documentos, plantillas y contratos (CDP-60).

También carga las dos plantillas de contrato que antes solo existían en memoria.

Revisión: 0001
Anterior: ninguna
Fecha: 2026-11-27
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from app.persistencia.repositorio_plantilla import PLANTILLAS_BASE

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

FORMAS_PAGO = "forma_pago IN ('HONORARIO_MENSUAL', 'VALOR_TOTAL_DIVIDIDO')"


def upgrade() -> None:
    op.create_table(
        "colaborador",
        sa.Column("id_colaborador", sa.Integer(), nullable=False),
        sa.Column("nombre_completo", sa.Text(), nullable=False),
        sa.Column("numero_documento", sa.Text(), nullable=False),
        sa.Column("correo", sa.Text(), nullable=False),
        sa.Column("banco", sa.Text(), nullable=False),
        sa.Column("numero_cuenta", sa.Text(), nullable=False),
        sa.Column("estado", sa.String(10), nullable=False),
        sa.PrimaryKeyConstraint("id_colaborador", name="pk_colaborador"),
        sa.UniqueConstraint("numero_documento", name="uq_colaborador_numero_documento"),
        sa.CheckConstraint("estado IN ('ACTIVO', 'INACTIVO')", name="ck_colaborador_estado"),
    )
    op.create_table(
        "vinculacion",
        sa.Column("id_vinculacion", sa.Integer(), nullable=False),
        sa.Column("id_colaborador", sa.Integer(), nullable=False),
        sa.Column("proyecto", sa.Text(), nullable=False),
        sa.Column("cargo", sa.Text(), nullable=False),
        sa.Column("fecha_inicio", sa.Date(), nullable=False),
        sa.Column("fecha_fin", sa.Date(), nullable=False),
        sa.Column("forma_pago", sa.String(30), nullable=False),
        sa.Column("valor_mensual", sa.Numeric(14, 2), nullable=True),
        sa.Column("valor_total", sa.Numeric(14, 2), nullable=True),
        sa.Column("numero_meses", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id_vinculacion", name="pk_vinculacion"),
        sa.ForeignKeyConstraint(["id_colaborador"], ["colaborador.id_colaborador"],
                                name="fk_vinculacion_id_colaborador"),
        sa.CheckConstraint(FORMAS_PAGO, name="ck_vinculacion_forma_pago"),
    )
    op.create_index("ix_vinculacion_id_colaborador", "vinculacion", ["id_colaborador"])
    op.create_table(
        "documento_soporte",
        sa.Column("id_documento", sa.Integer(), nullable=False),
        sa.Column("id_colaborador", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(30), nullable=False),
        sa.Column("nombre_archivo", sa.Text(), nullable=False),
        sa.Column("contenido", sa.LargeBinary(), nullable=False),
        sa.Column("fecha_carga", sa.Date(), nullable=False),
        sa.PrimaryKeyConstraint("id_documento", name="pk_documento_soporte"),
        sa.ForeignKeyConstraint(["id_colaborador"], ["colaborador.id_colaborador"],
                                name="fk_documento_soporte_id_colaborador"),
        sa.UniqueConstraint("id_colaborador", "tipo",
                            name="uq_documento_soporte_id_colaborador_tipo"),
        sa.CheckConstraint(
            "tipo IN ('CEDULA', 'CERTIFICACION_BANCARIA', 'RUT', 'HOJA_DE_VIDA')",
            name="ck_documento_soporte_tipo"),
    )
    plantilla = op.create_table(
        "plantilla_contrato",
        sa.Column("id_plantilla", sa.Integer(), nullable=False),
        sa.Column("forma_pago", sa.String(30), nullable=False),
        sa.Column("titulo", sa.Text(), nullable=False),
        sa.Column("clausulas", JSONB(), nullable=False),
        sa.Column("vigente", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id_plantilla", name="pk_plantilla_contrato"),
        sa.CheckConstraint(FORMAS_PAGO, name="ck_plantilla_contrato_forma_pago"),
    )
    op.create_index("uq_plantilla_contrato_vigente", "plantilla_contrato", ["forma_pago"],
                    unique=True, postgresql_where=sa.text("vigente"))
    op.create_table(
        "contrato",
        sa.Column("id_contrato", sa.Integer(), nullable=False),
        sa.Column("id_colaborador", sa.Integer(), nullable=False),
        sa.Column("id_vinculacion", sa.Integer(), nullable=False),
        sa.Column("numero", sa.String(30), nullable=False),
        sa.Column("proyecto", sa.Text(), nullable=False),
        sa.Column("forma_pago", sa.String(30), nullable=False),
        sa.Column("pdf", sa.LargeBinary(), nullable=False),
        sa.Column("fecha_generacion", sa.Date(), nullable=False),
        sa.PrimaryKeyConstraint("id_contrato", name="pk_contrato"),
        sa.ForeignKeyConstraint(["id_colaborador"], ["colaborador.id_colaborador"],
                                name="fk_contrato_id_colaborador"),
        sa.ForeignKeyConstraint(["id_vinculacion"], ["vinculacion.id_vinculacion"],
                                name="fk_contrato_id_vinculacion"),
        sa.UniqueConstraint("id_vinculacion", name="uq_contrato_id_vinculacion"),
        sa.UniqueConstraint("numero", name="uq_contrato_numero"),
        sa.CheckConstraint(FORMAS_PAGO, name="ck_contrato_forma_pago"),
    )
    op.create_index("ix_contrato_id_colaborador", "contrato", ["id_colaborador"])

    op.bulk_insert(plantilla, [
        {"forma_pago": base.forma_pago.value, "titulo": base.titulo,
         "clausulas": base.clausulas, "vigente": base.vigente}
        for base in PLANTILLAS_BASE.values()])


def downgrade() -> None:
    op.drop_table("contrato")
    op.drop_table("plantilla_contrato")
    op.drop_table("documento_soporte")
    op.drop_table("vinculacion")
    op.drop_table("colaborador")
