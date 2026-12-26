from contextlib import asynccontextmanager

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from sqlalchemy import text

from app.database import engine, settings, url


def connection_string():
    return url.set(
        drivername="postgresql",
        query={"sslmode": "require", "connect_timeout": "8"},
    ).render_as_string(hide_password=False)


def initialize():
    from langgraph.checkpoint.postgres import PostgresSaver

    with engine.begin() as db:
        db.execute(text("CREATE SCHEMA IF NOT EXISTS twiggy_chat"))

    with PostgresSaver.from_conn_string(connection_string()) as saver:
        saver.conn.execute("SET search_path TO twiggy_chat")
        saver.setup()


@asynccontextmanager
async def conversation_store(memory):
    if not settings.persist_chat:
        yield memory
        return

    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    async with await AsyncConnection.connect(
        connection_string(), autocommit=True, prepare_threshold=0, row_factory=dict_row
    ) as connection:
        await connection.execute("SET search_path TO twiggy_chat")
        yield AsyncPostgresSaver(connection)


if __name__ == "__main__":
    initialize()
