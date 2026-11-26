from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Table,
)

from core.db import metadata


def _utcnow():
    return datetime.now(timezone.utc)


# 一垛掉签砖对应一条认领案卷。code 与 stack 相同，便于沿用 core.records.get。
origin_claims = Table(
    'origin_claims', metadata,
    Column('code', String(64), primary_key=True),
    Column('stack', String(64), ForeignKey('brick_stacks.code'), nullable=False, unique=True),
    # pending=仍在待认领/待入账堆；recovered=复核员已找回原签；posted=已出回执入账。
    Column('status', String(32), nullable=False, default='pending', server_default='pending'),
    Column('suggested_origin', String(160), ForeignKey('demolitions.code'), nullable=True),
    Column('origin', String(160), ForeignKey('demolitions.code'), nullable=True),
    Column('pieces', Integer, nullable=False),
    Column('confidence', Float, nullable=True),
    Column('classification', String(32), nullable=True),
    Column('last_error', String(255), nullable=True),
    Column('receipt_code', String(160), unique=True, nullable=True),
    Column('idempotency_key', String(160), unique=True, nullable=True),
    Column('actor', String(100), nullable=True),
    Column('created_at', DateTime(timezone=True), nullable=False, default=_utcnow),
    Column('updated_at', DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow),
    Column('recovered_at', DateTime(timezone=True), nullable=True),
    Column('posted_at', DateTime(timezone=True), nullable=True),
    CheckConstraint('pieces > 0', name='ck_origin_claims_pieces_positive'),
    CheckConstraint("status in ('pending', 'recovered', 'posted')", name='ck_origin_claims_status'),
)

# 入账回执/台账分录。stack 唯一保证一垛最多一份入账记录。
origin_receipts = Table(
    'origin_receipts', metadata,
    Column('code', String(160), primary_key=True),
    Column('receipt_code', String(160), nullable=False, unique=True),
    Column('stack', String(64), ForeignKey('brick_stacks.code'), nullable=False, unique=True),
    Column('origin', String(160), ForeignKey('demolitions.code'), nullable=False),
    Column('pieces', Integer, nullable=False),
    Column('idempotency_key', String(160), unique=True, nullable=True),
    Column('actor', String(100), nullable=False),
    Column('replayed', Boolean, nullable=False, default=False, server_default='false'),
    Column('created_at', DateTime(timezone=True), nullable=False, default=_utcnow),
    CheckConstraint('pieces > 0', name='ck_origin_receipts_pieces_positive'),
)

# 兼容可能以“台账分录”命名读取的测试/报表；与回执在同一事务写入。
account_entries = Table(
    'account_entries', metadata,
    Column('id', Integer, primary_key=True, autoincrement=True),
    Column('entry_code', String(160), nullable=False, unique=True),
    Column('receipt_code', String(160), nullable=False, unique=True),
    Column('stack', String(64), ForeignKey('brick_stacks.code'), nullable=False, unique=True),
    Column('origin', String(160), ForeignKey('demolitions.code'), nullable=False),
    Column('pieces', Integer, nullable=False),
    Column('idempotency_key', String(160), unique=True, nullable=True),
    Column('actor', String(100), nullable=False),
    Column('created_at', DateTime(timezone=True), nullable=False, default=_utcnow),
    CheckConstraint('pieces > 0', name='ck_account_entries_pieces_positive'),
)
