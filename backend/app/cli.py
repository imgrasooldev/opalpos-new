"""Command-line tasks.

Create the first SaaS admin (the password is asked for, never passed on the command line):
    docker compose exec api python -m app.cli create-admin --name "Your Name" --email you@example.com
"""

import argparse
import asyncio
import getpass
import os
import sys

from app.core.database import SessionLocal, engine
from app.core.errors import AppError
from app.modules.admin import service


async def _create_admin(name: str, email: str, password: str, role: str) -> None:
    async with SessionLocal() as session:
        admin = await service.create_admin(session, name, email, password, role)
    await engine.dispose()
    print(f"Admin created: {admin.email}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-admin", help="Create a SaaS (platform) admin")
    create.add_argument("--name", required=True)
    create.add_argument("--email", required=True)
    create.add_argument("--role", choices=["super_admin", "support", "billing"], default="super_admin")
    args = parser.parse_args()

    if args.command == "create-admin":
        password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password (10+ characters): ")
        if len(password) < 10:
            sys.exit("Password must be at least 10 characters.")
        try:
            asyncio.run(_create_admin(args.name, args.email, password, args.role))
        except AppError as error:
            sys.exit(error.message)


if __name__ == "__main__":
    main()
