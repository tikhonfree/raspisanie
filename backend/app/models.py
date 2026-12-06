"""Таблицы базы данных. Описание — docs/02-architecture.md, раздел 4."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Admin(Base):
    """Учитель с доступом к приложению: руководитель (owner) или помощник (assistant)."""

    __tablename__ = "admins"
    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(200), default="")
    role: Mapped[str] = mapped_column(String(20), default="assistant")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Invite(Base):
    __tablename__ = "invites"
    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    created_by: Mapped[int] = mapped_column(BigInteger)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[object] = mapped_column(JSON)


class SchoolClass(Base):
    """Класс и все его правила дежурств."""

    __tablename__ = "classes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(40))
    weekdays: Mapped[list] = mapped_column(JSON, default=list)  # 1 = понедельник … 6 = суббота
    seats: Mapped[int] = mapped_column(Integer, default=2)
    duties_per_absence: Mapped[int] = mapped_column(Integer, default=2)
    max_consecutive: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_debt: Mapped[int | None] = mapped_column(Integer, nullable=True)
    auto_substitute: Mapped[bool] = mapped_column(Boolean, default=True)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Student(Base):
    __tablename__ = "students"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    position: Mapped[int] = mapped_column(Integer, default=0)
    active_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    archived_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Exclusion(Base):
    """Временное исключение из очереди (болезнь, санаторий)."""

    __tablename__ = "exclusions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    reason: Mapped[str] = mapped_column(String(300), default="")


class Adjustment(Base):
    """Стартовое состояние из мастера и ручные корректировки долга."""

    __tablename__ = "adjustments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    effective_date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(20))  # debt | credit | served
    delta: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(300), default="")
    author_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Holiday(Base):
    """Период без дежурств: каникулы, праздники, карантин."""

    __tablename__ = "holidays"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    class_id: Mapped[int | None] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), nullable=True)
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    title: Mapped[str] = mapped_column(String(200), default="")


class DutyDate(Base):
    __tablename__ = "duty_dates"
    __table_args__ = (UniqueConstraint("class_id", "date"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    seats: Mapped[int | None] = mapped_column(Integer, nullable=True)  # своё число мест на эту дату
    status: Mapped[str] = mapped_column(String(20), default="planned")  # planned | done | cancelled
    cancel_reason: Mapped[str] = mapped_column(String(300), default="")
    locked: Mapped[bool] = mapped_column(Boolean, default=False)

    slots: Mapped[list[DutySlot]] = relationship(
        back_populates="duty_date", cascade="all, delete-orphan", order_by="DutySlot.seat_no", lazy="selectin"
    )
    unavailable: Mapped[list[DutyUnavailable]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class DutySlot(Base):
    """Место дежурного: кто назначен, отметка, кто дежурил фактически."""

    __tablename__ = "duty_slots"
    __table_args__ = (
        UniqueConstraint("duty_date_id", "seat_no"),
        UniqueConstraint("duty_date_id", "planned_student_id"),
        UniqueConstraint("duty_date_id", "actual_student_id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    duty_date_id: Mapped[int] = mapped_column(ForeignKey("duty_dates.id", ondelete="CASCADE"), index=True)
    seat_no: Mapped[int] = mapped_column(Integer)
    planned_student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), nullable=True)
    planned_kind: Mapped[str] = mapped_column(String(20), default="regular")
    attendance: Mapped[str] = mapped_column(String(20), default="pending")  # pending | present | absent
    actual_student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), nullable=True)
    actual_kind: Mapped[str | None] = mapped_column(String(20), nullable=True)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)

    duty_date: Mapped[DutyDate] = relationship(back_populates="slots")


class DutyUnavailable(Base):
    """Ученик, которого не было в школе в день дежурства (не назначался — без штрафа)."""

    __tablename__ = "duty_unavailable"
    duty_date_id: Mapped[int] = mapped_column(ForeignKey("duty_dates.id", ondelete="CASCADE"), primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), primary_key=True)


class AuditLog(Base):
    """Журнал всех изменений. Записи только добавляются."""

    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    actor_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    actor_name: Mapped[str] = mapped_column(String(200), default="")
    action: Mapped[str] = mapped_column(String(40))
    class_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text)
    details: Mapped[object | None] = mapped_column(JSON, nullable=True)


class SentNotification(Base):
    """Отметка об отправленном уведомлении, чтобы не отправлять его дважды."""

    __tablename__ = "sent_notifications"
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
