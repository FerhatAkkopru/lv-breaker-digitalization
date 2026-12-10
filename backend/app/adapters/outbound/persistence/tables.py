"""Database tables for orders.

Hierarchy and searchable values are real columns: order -> panel -> device -> field,
so "find the device with this ID number" is an indexed query on fields(name, value).
The machine readings behind a field are evidence that is shown but never searched,
so they are kept as a JSONB list on the field row instead of a separate table.
"""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData(
    naming_convention={  # stable constraint names, so Alembic migrations stay readable
        "ix": "ix_%(column_0_label)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)

orders = Table(
    "orders",
    metadata,
    Column("order_no", String(10), primary_key=True),
    Column("customer", String(200), nullable=False, server_default=""),
    Column("cubicle_type", String(100), nullable=False, server_default=""),
    Column("version", Integer, nullable=False),
    Column("updated_by", String(100)),  # who made the latest change
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

panels = Table(
    "panels",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("order_no", ForeignKey("orders.order_no", ondelete="CASCADE"), nullable=False),
    Column("number", Integer, nullable=False),
    Column("no_devices", Boolean, nullable=False),
    UniqueConstraint("order_no", "number"),
)

devices = Table(
    "devices",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("panel_id", ForeignKey("panels.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("position", Integer, nullable=False),  # keeps the order devices were added in
    Column("device_type", String(50), nullable=False, index=True),
    Column("status", String(20), nullable=False),
    Column("approved_by", String(100)),
)

photos = Table(
    "photos",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("device_id", ForeignKey("devices.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("position", Integer, nullable=False),
    Column("stored_name", String(100), nullable=False, unique=True),
)

fields = Table(
    "fields",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("device_id", ForeignKey("devices.id", ondelete="CASCADE"), nullable=False),
    Column("name", String(50), nullable=False),
    Column("value", String(200)),
    Column("status", String(20), nullable=False),
    Column("confirmed_by", String(100)),
    Column("format_override", Boolean, nullable=False),
    Column("readings", JSONB, nullable=False),
    UniqueConstraint("device_id", "name"),
    Index("ix_fields_name_value", "name", "value"),  # search by ID number etc.
)
