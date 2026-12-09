

import os
import struct
import logging

import pyodbc

from azure.identity import AzureCliCredential, DefaultAzureCredential
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker, declarative_base

logger = logging.getLogger(__name__)

# ============================================================
# 1. Azure SQL configuration
# ============================================================

SQL_SERVER = os.environ["AZURE_SQL_SERVER"]
SQL_DATABASE = os.environ["AZURE_SQL_DATABASE"]

SQL_SCOPE = "https://database.windows.net/.default"

# ============================================================
# 2. Microsoft Entra credential
# ============================================================

# Local development:
#   Uses Azure CLI credentials when logged in with az login.
#
# Azure App Service:
#   Uses the system-assigned Managed Identity.
#
if os.getenv("WEBSITE_INSTANCE_ID"):
    credential = DefaultAzureCredential()
else:
    credential = AzureCliCredential()

# ============================================================
# 3. ODBC connection configuration
# ============================================================

connection_string = (
    "Driver={ODBC Driver 18 for SQL Server};"
    f"Server=tcp:{SQL_SERVER},1433;"
    f"Database={SQL_DATABASE};"
    "Encrypt=yes;"
    "TrustServerCertificate=no;"
    "Connection Timeout=30;"
)


# ============================================================
# 4. Create authenticated SQL connection
# ============================================================

def get_connection():
    """
    Create an Azure SQL connection using a Microsoft Entra
    access token obtained through DefaultAzureCredential.
    """

    token = credential.get_token(SQL_SCOPE).token

    token_bytes = token.encode("utf-16-le")

    token_struct = struct.pack(
        f"<I{len(token_bytes)}s",
        len(token_bytes),
        token_bytes,
    )

    return pyodbc.connect(
        connection_string,
        attrs_before={
            1256: token_struct,
        },
    )


# ============================================================
# 5. SQLAlchemy engine
# ============================================================

connection_url = URL.create(
    "mssql+pyodbc",
    query={
        "driver": "ODBC Driver 18 for SQL Server",
        "Encrypt": "yes",
        "TrustServerCertificate": "no",
    },
)

engine = create_engine(
    connection_url,
    creator=get_connection,
    pool_pre_ping=True,
    pool_recycle=1800,
)


# ============================================================
# 6. SQLAlchemy session factory
# ============================================================

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


# ============================================================
# 7. Declarative model base
# ============================================================

Base = declarative_base()


# ============================================================
# 8. FastAPI database dependency
# ============================================================

def get_db():
    """
    Provide one SQLAlchemy session per FastAPI request.

    The session is automatically closed after the request.
    """

    db = SessionLocal()

    try:
        yield db

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


# ============================================================
# 9. Database connectivity verification
# ============================================================

def test_database_connection():
    """
    Test Azure SQL connectivity.
    """

    from sqlalchemy import text

    try:
        with engine.connect() as connection:
            result = connection.execute(
                text("SELECT 1")
            ).scalar()

            logger.info(
                "Azure SQL connection successful. Result: %s",
                result,
            )

            return result == 1

    except Exception:
        logger.exception("Azure SQL connection failed")
        raise
