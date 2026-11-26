from contextlib import asynccontextmanager
import logging

from fastapi import Depends, FastAPI
from sqlalchemy import text

from core import auth
from core.db import metadata, transaction
from core.config import SEED_DEMO
from core.middleware import install
from core.migrate import run_migrations
from core.queueing import broker, view
from domain.routes import install_routes
from scripts.seed_demo import seed

@asynccontextmanager
async def lifespan(app):
    from core.db import engine
    metadata.create_all(engine)
    run_migrations()
    if SEED_DEMO:
        try:
            seed()
        except Exception:
            logging.getLogger('uvicorn.error').exception('demo seed failed')
    yield

def _unique_operation_id(route):
    methods = '_'.join(sorted(getattr(route, 'methods', set()) or set())).lower()
    path = getattr(route, 'path', '')
    return f'{route.name}_{methods}_{path}'.replace('/', '_').strip('_')


app = FastAPI(lifespan=lifespan, generate_unique_id_function=_unique_operation_id)
install(app)
app.include_router(auth.router)
install_routes(app)

@app.get('/health')
def health():
    with transaction() as conn:
        conn.execute(text('SELECT 1'))
    return {'ok': bool(broker.ping())}

@app.get('/compute/{token}')
def compute(token: str, user=Depends(auth.actor)):
    return view(user, token)
