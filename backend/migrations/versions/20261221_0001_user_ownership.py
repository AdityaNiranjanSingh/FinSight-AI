
"""Add ownership columns and preserve old rows under a locked legacy owner."""

from alembic import op
import sqlalchemy as sa
import secrets

from app.core.database import Base
import app.models  # noqa: F401

revision = "20261221_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "users" not in tables:
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(100), nullable=False),
            sa.Column("email", sa.String(255), nullable=False, unique=True),
            sa.Column("hashed_password", sa.String(255), nullable=False),
        )
        op.create_index("ix_users_id", "users", ["id"], unique=False)
        op.create_index("ix_users_email", "users", ["email"], unique=True)
    else:
        user_columns = {
            c["name"] for c in inspector.get_columns("users")
        }
        if "hashed_password" not in user_columns:
            op.add_column(
                "users",
                sa.Column("hashed_password", sa.String(255), nullable=True),
            )

    # Create any missing application tables for a fresh installation.
    Base.metadata.create_all(bind=bind)

    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    user_table = sa.table(
        "users",
        sa.column("id", sa.Integer),
        sa.column("name", sa.String),
        sa.column("email", sa.String),
        sa.column("hashed_password", sa.String),
    )

    legacy_id = bind.execute(
        sa.select(user_table.c.id).where(
            user_table.c.email == "legacy-data@finsight.invalid"
        )
    ).scalar()

    if legacy_id is None:
        legacy_id = bind.execute(
            user_table.insert()
            .values(
                name="Legacy imported data",
                email="legacy-data@finsight.invalid",
                hashed_password=secrets.token_urlsafe(48),
            )
            .returning(user_table.c.id)
        ).scalar_one()

    for table_name in ("accounts", "transactions", "budgets"):
        if table_name not in tables:
            continue

        columns = {
            c["name"] for c in inspector.get_columns(table_name)
        }

        # Fresh installations already have owner_id and its FK/index.
        if "owner_id" in columns:
            continue

        op.add_column(
            table_name,
            sa.Column("owner_id", sa.Integer(), nullable=True),
        )

        table = sa.table(
            table_name,
            sa.column("owner_id", sa.Integer),
        )

        bind.execute(
            table.update()
            .where(table.c.owner_id.is_(None))
            .values(owner_id=legacy_id)
        )

        with op.batch_alter_table(table_name) as batch:
            batch.alter_column(
                "owner_id",
                existing_type=sa.Integer(),
                nullable=False,
            )
            batch.create_foreign_key(
                f"fk_{table_name}_owner_id_users",
                "users",
                ["owner_id"],
                ["id"],
                ondelete="CASCADE",
            )

        op.create_index(
            f"ix_{table_name}_owner_id",
            table_name,
            ["owner_id"],
            unique=False,
        )


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    for table_name in ("budgets", "transactions", "accounts"):
        if table_name not in inspector.get_table_names():
            continue

        with op.batch_alter_table(table_name) as batch:
            batch.drop_constraint(
                f"fk_{table_name}_owner_id_users",
                type_="foreignkey",
            )
            batch.drop_column("owner_id")

        op.drop_index(
            f"ix_{table_name}_owner_id",
            table_name=table_name,
        )

    if "users" in inspector.get_table_names():
        columns = {
            c["name"] for c in inspector.get_columns("users")
        }

        if "hashed_password" in columns:
            op.drop_column("users", "hashed_password")

