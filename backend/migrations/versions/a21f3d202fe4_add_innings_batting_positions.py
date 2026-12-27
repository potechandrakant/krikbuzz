
"""add innings batting positions

Revision ID: a21f3d202fe4
Revises: 45007ed44a6d
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a21f3d202fe4"
down_revision: Union[str, None] = "45007ed44a6d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)

    existing_columns = {
        column["name"]
        for column in inspector.get_columns("innings")
    }

    existing_foreign_keys = inspector.get_foreign_keys("innings")

    def has_player_foreign_key(column_name: str) -> bool:
        return any(
            fk.get("constrained_columns") == [column_name]
            and fk.get("referred_table") == "players"
            for fk in existing_foreign_keys
        )

    # Batch mode supports SQLite table alterations and also works
    # with PostgreSQL.
    with op.batch_alter_table("innings") as batch_op:

        if "striker_id" not in existing_columns:
            batch_op.add_column(
                sa.Column("striker_id", sa.String(), nullable=True)
            )

        if "non_striker_id" not in existing_columns:
            batch_op.add_column(
                sa.Column("non_striker_id", sa.String(), nullable=True)
            )

        if not has_player_foreign_key("striker_id"):
            batch_op.create_foreign_key(
                "fk_innings_striker_id_players",
                "players",
                ["striker_id"],
                ["id"],
            )

        if not has_player_foreign_key("non_striker_id"):
            batch_op.create_foreign_key(
                "fk_innings_non_striker_id_players",
                "players",
                ["non_striker_id"],
                ["id"],
            )


def downgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)

    existing_columns = {
        column["name"]
        for column in inspector.get_columns("innings")
    }

    existing_foreign_keys = {
        fk.get("name")
        for fk in inspector.get_foreign_keys("innings")
    }

    with op.batch_alter_table("innings") as batch_op:

        if "fk_innings_non_striker_id_players" in existing_foreign_keys:
            batch_op.drop_constraint(
                "fk_innings_non_striker_id_players",
                type_="foreignkey",
            )

        if "fk_innings_striker_id_players" in existing_foreign_keys:
            batch_op.drop_constraint(
                "fk_innings_striker_id_players",
                type_="foreignkey",
            )

        if "non_striker_id" in existing_columns:
            batch_op.drop_column("non_striker_id")

        if "striker_id" in existing_columns:
            batch_op.drop_column("striker_id")
