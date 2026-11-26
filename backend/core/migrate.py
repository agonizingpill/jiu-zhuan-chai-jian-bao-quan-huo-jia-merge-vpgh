"""轻量幂等迁移。

测试和全新部署会由 metadata.create_all 直接得到最新结构；这里只处理旧的
brick_stacks 表：掉签垛允许 origin/wet 为空，并补齐认领状态列。
"""
from sqlalchemy import inspect, text

from core.db import engine


def _has_column(columns, name):
    return any(column['name'] == name for column in columns)


def run_migrations():
    inspector = inspect(engine)
    if 'brick_stacks' not in inspector.get_table_names():
        return

    dialect = engine.dialect.name
    columns = inspector.get_columns('brick_stacks')
    column_names = {column['name'] for column in columns}

    with engine.begin() as conn:
        if dialect == 'postgresql':
            if 'origin' in column_names:
                conn.execute(text('ALTER TABLE brick_stacks ALTER COLUMN origin DROP NOT NULL'))
            if 'wet' in column_names:
                conn.execute(text('ALTER TABLE brick_stacks ALTER COLUMN wet DROP NOT NULL'))

            additions = {
                'claim_status': "ALTER TABLE brick_stacks ADD COLUMN IF NOT EXISTS claim_status VARCHAR(32) NOT NULL DEFAULT 'labelled'",
                'status': "ALTER TABLE brick_stacks ADD COLUMN IF NOT EXISTS status VARCHAR(32) NOT NULL DEFAULT 'labelled'",
                'claimed': 'ALTER TABLE brick_stacks ADD COLUMN IF NOT EXISTS claimed BOOLEAN NOT NULL DEFAULT TRUE',
                'accounted': 'ALTER TABLE brick_stacks ADD COLUMN IF NOT EXISTS accounted BOOLEAN NOT NULL DEFAULT TRUE',
                'receipt_code': 'ALTER TABLE brick_stacks ADD COLUMN IF NOT EXISTS receipt_code VARCHAR(160)',
            }
            for name, statement in additions.items():
                if name not in column_names:
                    conn.execute(text(statement))

            conn.execute(text("""
                UPDATE brick_stacks
                   SET claim_status = CASE WHEN receipt_code IS NOT NULL THEN 'posted'
                                          WHEN origin IS NULL THEN 'pending'
                                          ELSE 'labelled' END,
                       status = CASE WHEN receipt_code IS NOT NULL THEN 'posted'
                                     WHEN origin IS NULL THEN 'pending'
                                     ELSE 'labelled' END,
                       claimed = TRUE,
                       accounted = CASE WHEN receipt_code IS NOT NULL THEN TRUE
                                        WHEN origin IS NOT NULL THEN TRUE
                                        ELSE FALSE END
                 WHERE claim_status IS DISTINCT FROM CASE WHEN receipt_code IS NOT NULL THEN 'posted'
                                                          WHEN origin IS NULL THEN 'pending'
                                                          ELSE 'labelled' END
                    OR status IS DISTINCT FROM CASE WHEN receipt_code IS NOT NULL THEN 'posted'
                                                    WHEN origin IS NULL THEN 'pending'
                                                    ELSE 'labelled' END
            """))
        # SQLite/MySQL 主要用于本地或测试且通常为新建库；旧库升级可由外部迁移系统处理。


if __name__ == '__main__':
    run_migrations()
