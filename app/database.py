import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

# Load environment variables manually from .env file
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
env_path = os.path.join(parent_dir, ".env")

if os.path.exists(env_path):
    is_testing = os.getenv("TESTING") == "True"
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, val = line.split("=", 1)
                k = key.strip()
                if is_testing:
                    if k not in os.environ:
                        os.environ[k] = val.strip()
                else:
                    os.environ[k] = val.strip()

# Default database url
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./url_shortener.db")

# Create MySQL database if it doesn't exist yet
if DATABASE_URL.startswith("mysql"):
    from sqlalchemy.engine import make_url
    import pymysql
    try:
        db_url = make_url(DATABASE_URL)
        temp_conn = pymysql.connect(
            host=db_url.host or "127.0.0.1",
            port=db_url.port or 3306,
            user=db_url.username or "root",
            password=db_url.password or "",
            charset="utf8mb4"
        )
        try:
            with temp_conn.cursor() as cursor:
                cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{db_url.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;")
            temp_conn.commit()
        finally:
            temp_conn.close()
    except Exception as e:
        print(f"Warning: Auto-database creation attempt failed: {e}")

# SQLite connection arguments
connect_args = {}
if DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

# Create Engine
engine = create_engine(DATABASE_URL, connect_args=connect_args)

# Session Creator
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for models
Base = declarative_base()

# Dependency to get db session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
