"""ReadingQueue on PostgreSQL.

claim_next() does two things in one transaction:
1. Adds a job for every photo waiting to be read that has none yet. Uploading (or a person asking
   for another try) only marks the photo as pending in the same transaction as the order, so there
   is never a photo without a job or a job without a photo for long.
2. Takes the oldest queued job, or one whose worker has held it longer than the lease, with
   SELECT ... FOR UPDATE SKIP LOCKED: a second worker skips a row the first one is taking.

The job row is locked only while it is taken, never during the OCR itself.
"""

from datetime import timedelta

from sqlalchemy import Engine, and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from app.adapters.outbound.persistence.tables import devices, panels, photos, reading_jobs
from app.core.domain.entities import PhotoStatus
from app.core.ports.reading_queue import ReadingJob

MAX_ERROR_LENGTH = 200


class SqlReadingQueue:
    def __init__(self, engine: Engine, lease: timedelta = timedelta(minutes=10)):
        self._engine = engine
        self._lease = lease

    def claim_next(self) -> ReadingJob | None:
        with self._engine.begin() as conn:
            waiting = (
                select(photos.c.id, panels.c.order_no, photos.c.device_id)
                .select_from(photos.join(devices).join(panels))
                .where(photos.c.status == PhotoStatus.PENDING.value)
            )
            conn.execute(
                insert(reading_jobs)
                .from_select(["photo_id", "order_no", "device_id"], waiting)
                .on_conflict_do_nothing(index_elements=["photo_id"])
            )

            takeable = or_(
                reading_jobs.c.state == "queued",
                and_(reading_jobs.c.state == "working", reading_jobs.c.started_at < func.now() - self._lease),
            )
            next_job = (
                select(reading_jobs.c.photo_id)
                .where(takeable)
                .order_by(reading_jobs.c.queued_at)
                .limit(1)
                .with_for_update(skip_locked=True)
                .scalar_subquery()
            )
            row = conn.execute(
                update(reading_jobs)
                .where(reading_jobs.c.photo_id == next_job)
                .values(state="working", started_at=func.now(), attempts=reading_jobs.c.attempts + 1)
                .returning(reading_jobs.c.order_no, reading_jobs.c.device_id, reading_jobs.c.photo_id, reading_jobs.c.attempts)
            ).one_or_none()

        if row is None:
            return None
        return ReadingJob(row.order_no, row.device_id, row.photo_id, row.attempts)

    def finish(self, job: ReadingJob) -> None:
        with self._engine.begin() as conn:
            conn.execute(delete(reading_jobs).where(reading_jobs.c.photo_id == job.photo_id))

    def release(self, job: ReadingJob, error: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                update(reading_jobs)
                .where(reading_jobs.c.photo_id == job.photo_id)
                .values(state="queued", started_at=None, queued_at=func.now(), last_error=error[:MAX_ERROR_LENGTH])
            )
