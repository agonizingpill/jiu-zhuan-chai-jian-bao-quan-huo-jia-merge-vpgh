from contextlib import contextmanager

from sqlalchemy import MetaData, create_engine
from sqlalchemy.pool import StaticPool

from core.config import DATABASE_URL

metadata = MetaData()
engine_kwargs = {'pool_pre_ping': True}
if DATABASE_URL.startswith('sqlite'):
    # FastAPI/TestClient may execute endpoints and tests from different threads.
    engine_kwargs['connect_args'] = {'check_same_thread': False}
    if ':memory:' in DATABASE_URL or DATABASE_URL in ('sqlite://', 'sqlite:///:memory:'):
        engine_kwargs['poolclass'] = StaticPool
engine = create_engine(DATABASE_URL, **engine_kwargs)

@contextmanager
def transaction():
    with engine.begin() as conn:
        yield conn
