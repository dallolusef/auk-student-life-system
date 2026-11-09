"""Create the local SQLite database.

Run from ``backend/``:

    python -m app.init_db
"""

from app.config import get_database_url
from app.database import init_db


def main() -> None:
    init_db()
    print(f"Database initialized: {get_database_url()}")


if __name__ == "__main__":
    main()
