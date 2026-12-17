import pandas as pd
from sqlalchemy import Connection, delete, func, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

CHUNK_SIZE = 5000


def model_columns(model) -> list[str]:
    return [c.name for c in model.__table__.columns if c.name != "id"]


def to_records(df: pd.DataFrame) -> list[dict]:
    clean = df.astype(object).where(df.notna(), None)
    return clean.to_dict("records")


def read_frame(conn: Connection, model, *where) -> pd.DataFrame:
    columns = [model.__table__.c[name] for name in model_columns(model)]
    return pd.read_sql(select(*columns).where(*where), conn)


def count_rows(conn: Connection, model) -> int:
    return conn.execute(select(func.count()).select_from(model)).scalar_one()


def insert_frame(conn: Connection, model, df: pd.DataFrame) -> int:
    columns = [c for c in model_columns(model) if c in df.columns]
    records = to_records(df[columns])
    for start in range(0, len(records), CHUNK_SIZE):
        conn.execute(insert(model), records[start : start + CHUNK_SIZE])
    return len(records)


def replace_frame(conn: Connection, model, df: pd.DataFrame) -> int:
    conn.execute(delete(model))
    return insert_frame(conn, model, df)


def already_ingested(conn: Connection, model, source_key: str) -> bool:
    row = conn.execute(select(model.source_key).where(model.source_key == source_key))
    return row.first() is not None


def mark_ingested(conn: Connection, model, source_key: str, **extra) -> None:
    statement = pg_insert(model).values(source_key=source_key, **extra)
    conn.execute(statement.on_conflict_do_nothing(index_elements=["source_key"]))
