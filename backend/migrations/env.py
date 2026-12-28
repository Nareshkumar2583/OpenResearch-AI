import os

from alembic import context
from dotenv import load_dotenv

from backend.app.database.connection import mysql_engine, sqlite_engine
from backend.app.database.models import Base

load_dotenv()


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is not None:
    migrate(connection)
else:
    mode = os.getenv("STORAGE_MODE", "SQLITE").strip().upper()
    engine = mysql_engine() if mode == "MYSQL" else sqlite_engine(os.getenv("SQLITE_PATH", "data/openresearch.db"))
    with engine.connect() as connection:
        migrate(connection)
