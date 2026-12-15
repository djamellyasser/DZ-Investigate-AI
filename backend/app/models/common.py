from sqlalchemy import BigInteger, CheckConstraint, Column, ForeignKey, Table, Text

from app.db.base import Base

SCHEMA = "banking"


def table(name, *items):
    return Table(name, Base.metadata, *items, schema=SCHEMA)


def col(name, dtype=Text, *, nullable=False, primary_key=False, fk=None):
    refs = [ForeignKey(f"{SCHEMA}.{fk}", ondelete="RESTRICT")] if fk else []
    return Column(name, dtype, *refs, nullable=nullable, primary_key=primary_key)


def key(name):
    return col(name, primary_key=True)


def texts(names):
    return [col(name) for name in names.split()]


def integers(names):
    return [col(name, BigInteger) for name in names.split()]


def choices(column, *values):
    return CheckConstraint(column + " IN (" + ", ".join("'" + v + "'" for v in values) + ")")


def nonnegative(names):
    return CheckConstraint(" AND ".join(f"{name} >= 0" for name in names.split()))
