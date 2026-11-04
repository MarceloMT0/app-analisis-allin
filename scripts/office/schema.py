from allin_api.config import get_settings
from sqlalchemy import create_engine, text

engine = create_engine(get_settings().database_url)
try:
    with engine.connect() as connection:
        print(connection.scalar(text("SELECT version_num FROM alembic_version")))
finally:
    engine.dispose()
