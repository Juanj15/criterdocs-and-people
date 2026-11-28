"""Cuentas de cobro de la HU-04 (CDP-32).

Revisión: 0002
Anterior: 0001
Fecha: 2026-11-28
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cuenta_cobro",
        sa.Column("id_cuenta", sa.Integer(), nullable=False),
        sa.Column("id_colaborador", sa.Integer(), nullable=False),
        sa.Column("id_vinculacion", sa.Integer(), nullable=False),
        sa.Column("consecutivo", sa.Integer(), nullable=False),
        sa.Column("periodo", sa.String(7), nullable=False),
        sa.Column("proyecto", sa.Text(), nullable=False),
        sa.Column("dias", sa.Integer(), nullable=False),
        sa.Column("valor", sa.Numeric(14, 2), nullable=False),
        sa.Column("estado", sa.String(10), nullable=False),
        sa.Column("pdf", sa.LargeBinary(), nullable=False),
        sa.Column("fecha_generacion", sa.Date(), nullable=False),
        sa.PrimaryKeyConstraint("id_cuenta", name="pk_cuenta_cobro"),
        sa.ForeignKeyConstraint(["id_colaborador"], ["colaborador.id_colaborador"],
                                name="fk_cuenta_cobro_id_colaborador"),
        sa.ForeignKeyConstraint(["id_vinculacion"], ["vinculacion.id_vinculacion"],
                                name="fk_cuenta_cobro_id_vinculacion"),
        sa.UniqueConstraint("id_colaborador", "consecutivo",
                            name="uq_cuenta_cobro_id_colaborador_consecutivo"),
        sa.UniqueConstraint("id_vinculacion", "periodo",
                            name="uq_cuenta_cobro_id_vinculacion_periodo"),
        sa.CheckConstraint("estado IN ('GENERADA', 'DEVUELTA', 'APROBADA', 'PAGADA')",
                           name="ck_cuenta_cobro_estado"),
    )
    op.create_index("ix_cuenta_cobro_periodo", "cuenta_cobro", ["periodo"])


def downgrade() -> None:
    op.drop_table("cuenta_cobro")
