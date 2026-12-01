"""Seed users and default tags, and optionally run the initial WooCommerce import.

    python -m app.seed                 # users + tags
    python -m app.seed --import        # ... plus initial full sync (demo or live store)

Passwords come from SEED_ADMIN_PASSWORD / SEED_STAFF_PASSWORD in .env (scripts/setup.ps1 generates
random ones). Existing users are never modified.
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import make_engine, make_session_factory
from app.integrations.woocommerce.factory import build_gateway
from app.models import Tag
from app.models.enums import Role
from app.services.sync import SyncService
from app.services.users import ensure_user

DEFAULT_TAGS = [("VIP", "amber"), ("Wholesale", "indigo"), ("Newsletter", "sky"), ("Needs attention", "rose"),
                ("Win-back", "violet"), ("Gift buyer", "emerald")]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--import", dest="do_import", action="store_true", help="run the initial full sync")
    args = parser.parse_args(argv)

    settings = get_settings()
    session = make_session_factory(make_engine(settings.database_url))()
    try:
        for email, name, secret, role in (
            (settings.seed_admin_email, "Admin User", settings.seed_admin_password, Role.ADMIN),
            (settings.seed_staff_email, "Staff User", settings.seed_staff_password, Role.STAFF),
        ):
            password = secret.get_secret_value()
            if not password:
                print(f"  ! skipped {email}: set SEED_{role.value.upper()}_PASSWORD in .env", file=sys.stderr)
                continue
            _, created = ensure_user(session, email, name, password, role.value)
            print(f"  {'created' if created else 'exists '} {role.value:5} user {email}")
        for name, color in DEFAULT_TAGS:
            if not session.scalar(select(Tag.id).where(func.lower(Tag.name) == name.lower())):
                session.add(Tag(name=name, color=color))
        session.commit()
        print(f"  tags ready: {', '.join(n for n, _ in DEFAULT_TAGS)}")

        if args.do_import:
            job = SyncService(session, build_gateway(settings), settings).run("full", trigger="initial")
            print(f"  initial import ({job.mode}): {job.status} {job.stats}")
            if job.error_summary:
                print(f"  error: {job.error_summary}", file=sys.stderr)
    finally:
        session.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
