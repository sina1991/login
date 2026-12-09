"""Manage the project catalog stored by a single login installation."""

import argparse
from contextlib import closing, contextmanager
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit


SCHEMA_VERSION = 1


@contextmanager
def database(path, *, initialize=False):
    uri = path.resolve().as_uri() + ("?mode=rwc" if initialize else "?mode=rw")
    with closing(sqlite3.connect(uri, uri=True, timeout=30)) as connection:
        connection.row_factory = sqlite3.Row
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if initialize and version == 0:
                if connection.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
                    raise ValueError("Unrecognized database. Existing state was preserved.")
                connection.execute("""
                    CREATE TABLE projects (
                        project_id TEXT PRIMARY KEY NOT NULL,
                        title TEXT NOT NULL,
                        url TEXT UNIQUE NOT NULL
                    )
                """)
                connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            elif version != SCHEMA_VERSION:
                raise ValueError(f"Unsupported catalog schema version: {version}")
            connection.execute("SELECT project_id, title, url FROM projects LIMIT 0")
            yield connection


def project_id(value):
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", value):
        raise argparse.ArgumentTypeError("Use a lowercase project ID, such as hybrid.")
    return value


def project_url(value):
    if not re.fullmatch(r"https://[a-z0-9.-]+(?::[0-9]+)?(?:/[^\s\\?#]*)?", value):
        raise argparse.ArgumentTypeError("Use an HTTPS URL without credentials, query, or fragment.")
    parts = urlsplit(value)
    try:
        parts.port
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error
    if not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
               for label in parts.hostname.split(".")):
        raise argparse.ArgumentTypeError("Invalid project hostname.")
    return value


def run(args):
    with database(args.db, initialize=args.action == "init") as connection:
        if args.action == "register":
            existing = connection.execute(
                "SELECT title, url FROM projects WHERE project_id = ?", (args.project_id,)
            ).fetchone()
            expected = (args.title, args.url)
            if existing is None:
                connection.execute(
                    "INSERT INTO projects VALUES (?, ?, ?)", (args.project_id, *expected)
                )
            elif tuple(existing) != expected:
                raise ValueError("Project registration conflicts with the existing record.")
        elif args.action == "remove":
            connection.execute("DELETE FROM projects WHERE project_id = ?", (args.project_id,))
        elif args.action == "list":
            projects = connection.execute(
                "SELECT project_id, title, url FROM projects ORDER BY project_id"
            )
            print(json.dumps([dict(project) for project in projects], ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("init")
    actions.add_parser("list")
    register = actions.add_parser("register")
    register.add_argument("project_id", type=project_id)
    register.add_argument("title")
    register.add_argument("url", type=project_url)
    actions.add_parser("remove").add_argument("project_id", type=project_id)
    try:
        run(parser.parse_args())
    except (ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Catalog error: {error}\n")


if __name__ == "__main__":
    main()
