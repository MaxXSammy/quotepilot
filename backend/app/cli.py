"""Administration from the command line. There is no self-registration."""

import argparse
import getpass
import sys

from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.roles import Role
from app.repositories.database import make_engine
from app.services import accounts, sample_data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-user", help="create a user account")
    create.add_argument("--email", required=True)
    create.add_argument("--name", required=True)
    create.add_argument("--role", action="append", required=True, choices=[r.value for r in Role])
    commands.add_parser("load-sample-data", help="add the invented sample tender")
    args = parser.parse_args(argv)

    if args.command == "load-sample-data":
        return _load_sample_data()

    password = getpass.getpass("Passwort: ")
    if password != getpass.getpass("Passwort wiederholen: "):
        print("Die Passwörter stimmen nicht überein.", file=sys.stderr)
        return 1

    engine = make_engine(Settings().database_url)
    try:
        with Session(engine) as db:
            accounts.create_user(
                db,
                email=args.email,
                display_name=args.name,
                password=password,
                roles=[Role(value) for value in args.role],
            )
    except accounts.AccountError as error:
        print(error, file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print("Benutzer angelegt.")
    return 0


def _load_sample_data() -> int:
    settings = Settings()
    engine = make_engine(settings.database_url)
    try:
        with Session(engine) as db:
            created = sample_data.load(db, settings.sample_data_dir)
    finally:
        engine.dispose()
    print("Beispieldaten geladen." if created else "Beispieldaten sind schon vorhanden.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
