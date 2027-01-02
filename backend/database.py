import os

# Database Connection URL
# Defaults to a local PostgreSQL container if not specified in environment variables
from urllib.parse import quote_plus

from db_error_redaction import install_db_error_redaction
from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

# Database Connection Configuration
DATABASE_URL = os.getenv("DATABASE_URL")

if DATABASE_URL:
    SQLALCHEMY_DATABASE_URL = DATABASE_URL
else:
    POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
    POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "")
    POSTGRES_DB = os.getenv("POSTGRES_DB", "postgres")
    POSTGRES_HOST = os.getenv("POSTGRES_HOST", "postgres")  # Usar 'postgres' por defecto (nombre del servicio)
    POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5432")

    # Construir URL escapando caracteres especiales en el password (como '@') si esta definido
    auth_part = POSTGRES_USER
    if POSTGRES_PASSWORD:
        auth_part = f"{POSTGRES_USER}:{quote_plus(POSTGRES_PASSWORD)}"

    SQLALCHEMY_DATABASE_URL = (
        f"postgresql://{auth_part}@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
    )

# Create SQLAlchemy engine
# Los errores de SQLAlchemy se registran en el log y no deben incluir los parametros de la sentencia (#732)
engine = create_engine(SQLALCHEMY_DATABASE_URL, hide_parameters=True)
# El mensaje del driver tambien lleva valores de fila: se deja solo SQLSTATE e identificadores (#739)
install_db_error_redaction(engine)

# Create SessionLocal class
# Each instance of SessionLocal will be a database session
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for ORM models
Base = declarative_base()


def get_db():
    """
    Dependency generator that creates a new database session for a request
    and closes it after the request is finished.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Tiempo maximo de espera de un bloqueo de fila/tabla en PostgreSQL (#664), en milisegundos.
LOCK_TIMEOUT_MS = 5000


def apply_lock_timeout(target_engine) -> None:
    """
    Fija lock_timeout en cada conexion nueva del motor indicado (solo PostgreSQL).

    Se llama unicamente desde main.py: scripts y migraciones comparten este motor y no deben
    tener limite de espera. El commit tras el SET evita que el rollback del pool lo deshaga.
    En otros dialectos no hace nada.
    """
    if target_engine.dialect.name != "postgresql":
        return

    def _set_lock_timeout(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute(f"SET lock_timeout = {int(LOCK_TIMEOUT_MS)}")
        cursor.close()
        dbapi_connection.commit()

    event.listen(target_engine, "connect", _set_lock_timeout)
