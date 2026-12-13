"""OrderRepository on PostgreSQL with SQLAlchemy Core.

An order is saved as a whole: inside one transaction its panels are deleted (devices,
photos and fields go with them through ON DELETE CASCADE) and written again. An order
holds at most a few dozen devices, so this is simple and fast enough, and the database
never ends up with half of an order.

Two people editing the same order: the order row has a version. Saving locks the row,
checks that the version is still the one that was loaded and increases it. If someone
else saved in between, ConcurrentModification is raised instead of silently overwriting.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, delete, distinct, func, insert, select, update

from app.adapters.outbound.persistence.tables import devices, fields, history, orders, panels, photos
from app.core.domain.device_types import DeviceType
from app.core.domain.entities import Device, DeviceStatus, Order, Panel, Photo, PhotoStatus
from app.core.domain.errors import ConcurrentModification, OrderNotFound
from app.core.domain.fields import Field, FieldStatus, Reading, Source
from app.core.domain.history import Action, HistoryEntry
from app.core.ports.order_repository import DeviceMatch, DeviceQuery, OrderSummary


class SqlOrderRepository:
    def __init__(self, engine: Engine):
        self._engine = engine

    # --- load -------------------------------------------------------------

    def get(self, order_no: str) -> Order | None:
        with self._engine.connect() as conn:
            row = conn.execute(select(orders).where(orders.c.order_no == order_no)).one_or_none()
            if row is None:
                return None
            order = Order(
                row.order_no,
                row.customer,
                row.cubicle_type,
                version=row.version,
                last_changed_by=row.updated_by,
                last_changed_at=row.updated_at,
            )
            for panel in self._load_panels(conn, order_no):
                order.panels[panel.number] = panel
            return order

    def _load_panels(self, conn: Connection, order_no: str) -> list[Panel]:
        panel_rows = conn.execute(
            select(panels).where(panels.c.order_no == order_no).order_by(panels.c.number)
        ).all()
        if not panel_rows:
            return []

        panel_ids = [p.id for p in panel_rows]
        device_rows = conn.execute(
            select(devices).where(devices.c.panel_id.in_(panel_ids)).order_by(devices.c.position)
        ).all()
        device_ids = [d.id for d in device_rows]

        photos_by_device: dict[Any, list[Photo]] = {}
        fields_by_device: dict[Any, list[Any]] = {}
        if device_ids:
            for p in conn.execute(
                select(photos).where(photos.c.device_id.in_(device_ids)).order_by(photos.c.position)
            ):
                photos_by_device.setdefault(p.device_id, []).append(
                    Photo(p.id, p.stored_name, PhotoStatus(p.status), p.error)
                )
            for f in conn.execute(select(fields).where(fields.c.device_id.in_(device_ids))):
                fields_by_device.setdefault(f.device_id, []).append(f)

        devices_by_panel: dict[int, list[Device]] = {}
        for d in device_rows:
            device = Device(
                DeviceType(d.device_type),
                id=d.id,
                photos=photos_by_device.get(d.id, []),
                status=DeviceStatus(d.status),
                approved_by=d.approved_by,
                second_opinion_error=d.second_opinion_error,
                second_opinion_pending=d.second_opinion_pending,
            )
            for f in fields_by_device.get(d.id, []):
                if f.name in device.fields:  # a field removed from the device type is skipped
                    device.fields[f.name] = _field_from_row(device.fields[f.name], f)
            devices_by_panel.setdefault(d.panel_id, []).append(device)

        return [
            Panel(p.number, devices=devices_by_panel.get(p.id, []), no_devices=p.no_devices) for p in panel_rows
        ]

    def list_summaries(self) -> list[OrderSummary]:
        # One query with counts; the order's devices and readings are not loaded for the list.
        query = (
            select(
                orders.c.order_no,
                orders.c.customer,
                orders.c.cubicle_type,
                orders.c.updated_by,
                orders.c.updated_at,
                func.count(distinct(panels.c.id)).label("panel_count"),
                func.count(devices.c.id).label("device_count"),
                func.count(devices.c.id).filter(devices.c.status == DeviceStatus.APPROVED.value).label("approved"),
            )
            .select_from(orders.outerjoin(panels).outerjoin(devices))
            .group_by(orders.c.order_no)
            .order_by(orders.c.updated_at.desc())
        )
        with self._engine.connect() as conn:
            return [
                OrderSummary(
                    order_no=row.order_no,
                    customer=row.customer,
                    cubicle_type=row.cubicle_type,
                    panel_count=row.panel_count,
                    device_count=row.device_count,
                    approved_device_count=row.approved,
                    last_changed_by=row.updated_by,
                    last_changed_at=row.updated_at,
                )
                for row in conn.execute(query)
            ]

    def find_devices(self, query: DeviceQuery, fields_to_search: tuple[str, ...], limit: int) -> list[DeviceMatch]:
        # "Current transformer 2" is the second of its type in its panel, whatever stands between
        numbered = select(
            devices.c.id,
            func.row_number()
            .over(partition_by=(devices.c.panel_id, devices.c.device_type), order_by=devices.c.position)
            .label("number"),
        ).subquery()
        found = (
            select(
                orders.c.order_no,
                orders.c.customer,
                panels.c.number,
                numbered.c.number.label("device_number"),
                devices.c.id,
                devices.c.device_type,
                devices.c.status,
            )
            .select_from(devices.join(panels).join(orders).join(numbered, numbered.c.id == devices.c.id))
            .order_by(orders.c.updated_at.desc(), panels.c.number, devices.c.position)
            .limit(limit)
        )
        if query.order_no:
            found = found.where(orders.c.order_no == query.order_no)
        if query.panel_number is not None:
            found = found.where(panels.c.number == query.panel_number)
        if query.device_type:
            found = found.where(devices.c.device_type == query.device_type)
        text_match = (fields.c.name.in_(fields_to_search)) & func.upper(fields.c.value).like(
            _contains(query.text.upper()), escape="\\"
        )
        if query.text:
            found = found.where(select(fields.c.device_id).where(fields.c.device_id == devices.c.id, text_match).exists())

        with self._engine.connect() as conn:
            rows = conn.execute(found).all()
            ids = [row.id for row in rows]
            values: dict[UUID, dict[str, str]] = {device_id: {} for device_id in ids}
            hits: dict[UUID, tuple[str, str]] = {}
            if ids:
                for row in conn.execute(
                    select(fields.c.device_id, fields.c.name, fields.c.value)
                    .where(fields.c.device_id.in_(ids), fields.c.value.is_not(None), fields.c.value != "")
                    .order_by(fields.c.name)
                ):
                    values[row.device_id][row.name] = row.value
                    if query.text and row.device_id not in hits and row.name in fields_to_search:
                        if query.text.upper() in row.value.upper():
                            hits[row.device_id] = (row.name, row.value)
        return [
            DeviceMatch(
                order_no=row.order_no,
                customer=row.customer,
                panel_number=row.number,
                device_number=row.device_number,
                device_id=row.id,
                device_type=row.device_type,
                approved=row.status == DeviceStatus.APPROVED.value,
                field=hits.get(row.id, (None, None))[0],
                value=hits.get(row.id, (None, None))[1],
                values=values[row.id],
            )
            for row in rows
        ]

    # --- delete -----------------------------------------------------------

    def delete(self, order_no: str, version: int) -> None:
        with self._engine.begin() as conn:
            stored = conn.execute(
                select(orders.c.version, orders.c.updated_by, orders.c.updated_at)
                .where(orders.c.order_no == order_no)
                .with_for_update()
            ).one_or_none()
            if stored is None:
                raise OrderNotFound(order_no)
            if stored.version != version:
                raise ConcurrentModification(order_no, stored.updated_by, stored.updated_at)
            # panels, devices, photos, fields, history and reading jobs go with it (ON DELETE CASCADE)
            conn.execute(delete(orders).where(orders.c.order_no == order_no))

    # --- save -------------------------------------------------------------

    def save(self, order: Order) -> None:
        with self._engine.begin() as conn:  # one transaction: all or nothing
            stored = conn.execute(
                select(orders.c.version, orders.c.updated_by, orders.c.updated_at)
                .where(orders.c.order_no == order.order_no)
                .with_for_update()
            ).one_or_none()

            if (stored.version if stored else 0) != order.version:
                raise ConcurrentModification(
                    order.order_no, stored.updated_by if stored else None, stored.updated_at if stored else None
                )

            new_version = order.version + 1
            values = {
                "customer": order.customer,
                "cubicle_type": order.cubicle_type,
                "version": new_version,
                "updated_by": order.last_changed_by,
                "updated_at": func.now(),
            }
            if stored is None:
                saved_at = conn.execute(
                    insert(orders).values(order_no=order.order_no, **values).returning(orders.c.updated_at)
                ).scalar_one()
            else:
                saved_at = conn.execute(
                    update(orders)
                    .where(orders.c.order_no == order.order_no)
                    .values(**values)
                    .returning(orders.c.updated_at)
                ).scalar_one()
                conn.execute(delete(panels).where(panels.c.order_no == order.order_no))

            self._insert_panels(conn, order)
            self._insert_history(conn, order.order_no, order.new_history)

        order.version = new_version  # only after the commit succeeded
        order.last_changed_at = saved_at
        order.new_history.clear()

    # --- history ----------------------------------------------------------

    def history(self, order_no: str, device_id: UUID | None, limit: int) -> list[HistoryEntry]:
        query = select(history).where(history.c.order_no == order_no).order_by(history.c.id.desc()).limit(limit)
        if device_id is not None:
            query = query.where(history.c.device_id == device_id)
        with self._engine.connect() as conn:
            return [
                HistoryEntry(
                    user=row.user_name,
                    action=Action(row.action),
                    panel_number=row.panel_number,
                    device_id=row.device_id,
                    detail=row.detail,
                    at=row.at,
                )
                for row in conn.execute(query)
            ]

    def add_history(self, order_no: str, entries: list[HistoryEntry]) -> None:
        with self._engine.begin() as conn:
            self._insert_history(conn, order_no, entries)

    @staticmethod
    def _insert_history(conn: Connection, order_no: str, entries: list[HistoryEntry]) -> None:
        if entries:
            conn.execute(
                insert(history),
                [
                    {
                        "order_no": order_no,
                        "user_name": entry.user,
                        "action": entry.action.value,
                        "panel_number": entry.panel_number,
                        "device_id": entry.device_id,
                        "detail": entry.detail,
                    }
                    for entry in entries
                ],
            )

    def _insert_panels(self, conn: Connection, order: Order) -> None:
        for panel in order.panels.values():
            panel_id = conn.execute(
                insert(panels)
                .values(order_no=order.order_no, number=panel.number, no_devices=panel.no_devices)
                .returning(panels.c.id)
            ).scalar_one()

            for position, device in enumerate(panel.devices):
                conn.execute(
                    insert(devices).values(
                        id=device.id,
                        panel_id=panel_id,
                        position=position,
                        device_type=device.device_type.value,
                        status=device.status.value,
                        approved_by=device.approved_by,
                        second_opinion_error=device.second_opinion_error,
                        second_opinion_pending=device.second_opinion_pending,
                    )
                )
                if device.photos:
                    conn.execute(
                        insert(photos),
                        [
                            {
                                "id": p.id,
                                "device_id": device.id,
                                "position": i,
                                "stored_name": p.stored_name,
                                "status": p.status.value,
                                "error": p.error,
                            }
                            for i, p in enumerate(device.photos)
                        ],
                    )
                conn.execute(insert(fields), [_field_to_row(device, f) for f in device.fields.values()])


def _field_to_row(device: Device, field: Field) -> dict[str, Any]:
    return {
        "device_id": device.id,
        "name": field.name,
        "value": field.value,
        "status": field.status.value,
        "confirmed_by": field.confirmed_by,
        "format_override": field.format_override,
        "readings": [
            {
                "value": r.value,
                "source": r.source.value,
                "photo_id": str(r.photo_id) if r.photo_id else None,
                "confidence": r.confidence,
                "corrected": r.corrected,
                "box": list(r.box) if r.box else None,
                "turn": r.turn,
            }
            for r in field.readings
        ],
    }


def _field_from_row(empty: Field, row: Any) -> Field:
    return Field(
        spec=empty.spec,
        readings=[
            Reading(
                value=r["value"],
                source=Source(r["source"]),
                photo_id=UUID(r["photo_id"]) if r["photo_id"] else None,
                confidence=r["confidence"],
                corrected=r["corrected"],
                box=tuple(r["box"]) if r.get("box") else None,  # rows saved before boxes existed have none
                turn=r.get("turn", 0),  # nor a turn: they were read upright
            )
            for r in row.readings
        ],
        value=row.value,
        status=FieldStatus(row.status),
        confirmed_by=row.confirmed_by,
        format_override=row.format_override,
    )


def _contains(text: str) -> str:
    """A LIKE pattern for text anywhere; wildcards in the text are searched for as they are."""
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
