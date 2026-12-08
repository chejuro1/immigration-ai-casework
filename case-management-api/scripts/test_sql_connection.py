
from sqlalchemy import text
from app.core.database import engine

try:
    with engine.connect() as connection:
        result = connection.execute(
            text("SELECT @@VERSION")
        )

        print("SQL connection successful!")
        print(result.scalar())

except Exception as exc:
    print("SQL connection failed:")
    print(exc)

finally:
    engine.dispose()
