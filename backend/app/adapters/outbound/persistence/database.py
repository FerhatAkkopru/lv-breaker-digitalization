"""Creates the SQLAlchemy engine from DATABASE_URL."""

from sqlalchemy import Engine, create_engine


def create_database_engine(url: str) -> Engine:
    # pool_pre_ping: drop connections the database closed (e.g. after a restart) instead of failing a request
    return create_engine(url, pool_pre_ping=True)
