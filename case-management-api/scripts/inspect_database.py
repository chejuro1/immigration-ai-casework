from sqlalchemy import inspect

from app.core.database import engine


def main():
    inspector = inspect(engine)

    print("Database tables:")

    for table_name in inspector.get_table_names():
        print(f"- {table_name}")

    print("\nCases table columns:")

    for column in inspector.get_columns("cases"):
        print(
            column["name"],
            column["type"],
            "nullable:",
            column["nullable"],
        )


if __name__ == "__main__":
    main()
