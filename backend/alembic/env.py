import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
from app.core.config import get_settings
from app.core.database import Base

# Import every model module here so Alembic autogenerate detects all tables
from app.modules.academics import models as _academics_models  # noqa: F401
from app.modules.auth import models as _auth_models  # noqa: F401
from app.modules.catering import models as _catering_models  # noqa: F401
from app.modules.cocurricular import models as _cocurricular_models  # noqa: F401
from app.modules.communications import models as _communications_models  # noqa: F401
from app.modules.finance import models as _finance_models  # noqa: F401
from app.modules.grading import models as _grading_models  # noqa: F401
from app.modules.learning import models as _learning_models  # noqa: F401
from app.modules.notifications import models as _notifications_models  # noqa: F401
from app.modules.public_site import models as _public_site_models  # noqa: F401
from app.modules.schools import models as _schools_models  # noqa: F401
from app.modules.staff import models as _staff_models  # noqa: F401
from app.modules.students import models as _students_models  # noqa: F401
from app.modules.timetables import models as _timetables_models  # noqa: F401
from app.modules.transport import models as _transport_models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_migration_url() -> str:
    return get_settings().migration_database_url


def run_migrations_offline() -> None:
    context.configure(
        url=get_migration_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_migration_url()

    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
