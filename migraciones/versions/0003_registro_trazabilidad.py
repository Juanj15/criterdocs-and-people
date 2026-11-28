"""Registro de trazabilidad de la HU-06, de solo inserción (CDP-65).

Un trigger rechaza UPDATE y DELETE sobre la tabla (RF-16).

Revisión: 0003
Anterior: 0002
Fecha: 2026-11-28
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "registro_trazabilidad",
        sa.Column("id_registro", sa.Integer(), nullable=False),
        sa.Column("id_colaborador", sa.Integer(), nullable=False),
        sa.Column("tipo_documento", sa.String(15), nullable=False),
        sa.Column("id_documento", sa.Integer(), nullable=False),
        sa.Column("numero_documento", sa.Text(), nullable=False),
        sa.Column("evento", sa.String(15), nullable=False),
        sa.Column("detalle", sa.Text(), nullable=False),
        sa.Column("fecha_hora", sa.DateTime(), nullable=False),
        sa.Column("usuario", sa.String(20), nullable=False),
        sa.PrimaryKeyConstraint("id_registro", name="pk_registro_trazabilidad"),
        sa.ForeignKeyConstraint(["id_colaborador"], ["colaborador.id_colaborador"],
                                name="fk_registro_trazabilidad_id_colaborador"),
        sa.CheckConstraint("tipo_documento IN ('CONTRATO', 'CUENTA_COBRO')",
                           name="ck_registro_trazabilidad_tipo_documento"),
        sa.CheckConstraint("evento IN ('GENERADO', 'ENVIADO', 'ENVIO_FALLIDO')",
                           name="ck_registro_trazabilidad_evento"),
    )
    op.create_index("ix_registro_trazabilidad_id_colaborador", "registro_trazabilidad",
                    ["id_colaborador"])
    op.create_index("ix_registro_trazabilidad_tipo_documento_id_documento",
                    "registro_trazabilidad", ["tipo_documento", "id_documento"])
    op.execute("""
        CREATE FUNCTION rechazar_cambios_de_trazabilidad() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'La trazabilidad no se puede modificar ni borrar (RF-16)';
        END;
        $$ LANGUAGE plpgsql
    """)
    op.execute("""
        CREATE TRIGGER trazabilidad_solo_insercion
        BEFORE UPDATE OR DELETE ON registro_trazabilidad
        FOR EACH ROW EXECUTE FUNCTION rechazar_cambios_de_trazabilidad()
    """)


def downgrade() -> None:
    op.drop_table("registro_trazabilidad")
    op.execute("DROP FUNCTION rechazar_cambios_de_trazabilidad()")
