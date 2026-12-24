import os
import sys
from pathlib import Path
from uuid import uuid4

from django.core.management import execute_from_command_line


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "reserve.settings")
    if sys.argv[1:2] != ["test"]:
        execute_from_command_line(sys.argv)
        return
    # A file database reproduces SQLite writer contention across connections.
    from django.conf import settings
    from django.db import connections
    database = Path(__file__).resolve().parent / f"test-{uuid4().hex}.sqlite3"
    settings.DATABASES["default"]["TEST"] = {"NAME": str(database)}
    try:
        execute_from_command_line(sys.argv)
    finally:
        connections.close_all()
        database.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
