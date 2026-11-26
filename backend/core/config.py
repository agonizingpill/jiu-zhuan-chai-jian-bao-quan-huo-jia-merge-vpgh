import os

DATABASE_URL = os.environ.get('DATABASE_URL', 'sqlite:///./local_workbench.db')
REDIS_URL = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
JWT_SECRET = os.environ.get('JWT_SECRET', 'local-test-secret-reclaimed-brick-racks')
SEED_DEMO = os.getenv('SEED_DEMO', 'false').lower() == 'true'
