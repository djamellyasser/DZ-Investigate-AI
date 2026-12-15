from contextlib import contextmanager
from datetime import date, datetime
from uuid import UUID

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from psycopg.types.json import Jsonb
from sqlalchemy import text


@contextmanager
def database(request):
    with request.app.state.engine.begin() as conn:
        conn.exec_driver_sql("SET LOCAL ROLE dz_portal")
        conn.exec_driver_sql("SET LOCAL statement_timeout = '12s'")
        yield conn


def query(conn, sql, **params):
    return [dict(row) for row in conn.execute(text(sql), params).mappings()]


def one(conn, sql, **params):
    return next(iter(query(conn, sql, **params)), None)


def payload(value):
    return Jsonb(jsonable_encoder(value, custom_encoder={UUID: str, date: str, datetime: lambda dt: dt.isoformat()}))


def accessible(conn, case_id, user, *, lock=False):
    row = one(conn, """SELECT * FROM portal.cases WHERE id=:id
              AND (analyst=:user OR :admin)""" + (" FOR UPDATE" if lock else ""),
              id=case_id, user=user.username, admin=user.role == "admin")
    if not row:
        raise HTTPException(404, "Investigation unavailable.")
    return row


def event(conn, case_id, kind, details):
    conn.execute(text("INSERT INTO portal.events(case_id,kind,payload) VALUES (:id,:kind,:data)"),
                 {"id": case_id, "kind": kind, "data": payload(details)})
