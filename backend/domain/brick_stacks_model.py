from sqlalchemy import Boolean, CheckConstraint, Column, Float, ForeignKey, Integer, String, Table, true

from core.db import metadata


brick_stacks = Table('brick_stacks', metadata,
    Column('code', String(64), primary_key=True),
    Column('origin', String(160), ForeignKey('demolitions.code'), nullable=True),
    Column('length', Float, nullable=False),
    Column('perforation', Float, nullable=False),
    Column('wet', Float, nullable=True),
    Column('weighed', Boolean, nullable=False),
    Column('pieces', Integer, nullable=False),
    Column('merged', Boolean, nullable=False),
    # 有原签的垛为 labelled；掉签登记后为 pending。recovered/posted 由认领流程维护。
    Column('claim_status', String(32), nullable=False, default='labelled', server_default='labelled'),
    Column('status', String(32), nullable=False, default='labelled', server_default='labelled'),
    Column('claimed', Boolean, nullable=False, default=True, server_default=true()),
    Column('accounted', Boolean, nullable=False, default=True, server_default=true()),
    Column('receipt_code', String(160), nullable=True),
    CheckConstraint('pieces > 0'),
    CheckConstraint('perforation between 0 and 1'),
)
