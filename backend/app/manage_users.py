"""Manage user accounts from the command line (the app has no user-admin screen yet).

    python -m app.manage_users list
    python -m app.manage_users add <email> --name "Full Name" [--role staff|admin]
    python -m app.manage_users set-password <email>
    python -m app.manage_users set-role <email> <admin|staff>
    python -m app.manage_users deactivate <email>
    python -m app.manage_users activate <email>

Wrapper (from CRM_CODE):  powershell -ExecutionPolicy Bypass -File scripts\\manage-users.ps1 <command> ...

Passwords are typed at a hidden prompt and never passed as arguments, so they don't end up in shell history.
Every change is written to the audit log. The last active admin can't be deactivated or demoted.
"""

from __future__ import annotations

import argparse
import getpass
from collections.abc import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import make_engine, make_session_factory
from app.core.security import hash_password
from app.domain.normalize import normalize_email
from app.models import User
from app.models.enums import Role
from app.services.audit import record_audit
from app.services.context import SYSTEM_ACTOR

MIN_PASSWORD_LENGTH = 10
ROLES = [r.value for r in Role]


class CommandError(Exception):
    """A user-facing error: printed as 'Error: ...' with exit code 1."""


def _find(db: Session, email: str) -> User:
    user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if user is None:
        raise CommandError(f"No user with e-mail {email}.")
    return user


def _ask_new_password(prompt: Callable[[str], str]) -> str:
    first = prompt(f"New password (at least {MIN_PASSWORD_LENGTH} characters): ")
    if len(first) < MIN_PASSWORD_LENGTH:
        raise CommandError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if first != prompt("Repeat the password: "):
        raise CommandError("The two passwords do not match. Nothing was changed.")
    return first


def _other_active_admins(db: Session, user: User) -> int:
    return db.scalar(select(func.count(User.id)).where(
        User.role == Role.ADMIN.value, User.is_active.is_(True), User.id != user.id)) or 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.manage_users", description="Manage StoreLink CRM accounts.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="list all accounts")
    add = sub.add_parser("add", help="create an account (asks for the password)")
    add.add_argument("email")
    add.add_argument("--name", required=True, help='full name, e.g. "Asha Rao"')
    add.add_argument("--role", choices=ROLES, default=Role.STAFF.value)
    sub.add_parser("set-password", help="set a new password for an account").add_argument("email")
    set_role = sub.add_parser("set-role", help="change an account's role")
    set_role.add_argument("email")
    set_role.add_argument("role", choices=ROLES)
    sub.add_parser("deactivate", help="block an account from signing in").add_argument("email")
    sub.add_parser("activate", help="allow a deactivated account to sign in again").add_argument("email")
    return parser


def main(argv: list[str] | None = None, *, session_factory: sessionmaker[Session] | None = None,
         prompt: Callable[[str], str] = getpass.getpass, out: Callable[[str], None] = print) -> int:
    args = _parser().parse_args(argv)
    factory = session_factory or make_session_factory(make_engine(get_settings().database_url))
    with factory() as db:
        try:
            _run(db, args, prompt, out)
        except CommandError as exc:
            db.rollback()
            out(f"Error: {exc}")
            return 1
    return 0


def _run(db: Session, args: argparse.Namespace, prompt: Callable[[str], str], out: Callable[[str], None]) -> None:
    if args.command == "list":
        users = db.scalars(select(User).order_by(User.id)).all()
        out(f"{'ID':>3}  {'E-MAIL':32} {'NAME':22} {'ROLE':6} ACTIVE")
        for u in users:
            out(f"{u.id:>3}  {u.email:32} {u.full_name[:22]:22} {u.role:6} {'yes' if u.is_active else 'no'}")
        return

    if args.command == "add":
        email = normalize_email(args.email)
        if email is None:
            raise CommandError(f"'{args.email}' is not a valid e-mail address.")
        if db.scalar(select(User.id).where(func.lower(User.email) == email)):
            raise CommandError(f"An account for {email} already exists. Use set-password to change its password.")
        user = User(email=email, full_name=args.name.strip(), role=args.role,
                    password_hash=hash_password(_ask_new_password(prompt)))
        db.add(user)
        db.flush()
        record_audit(db, SYSTEM_ACTOR, "user.created", "user", user.id, after={"email": email, "role": args.role})
        db.commit()
        out(f"Created {args.role} account {email}.")
        return

    user = _find(db, args.email)
    if args.command == "set-password":
        user.password_hash = hash_password(_ask_new_password(prompt))
        record_audit(db, SYSTEM_ACTOR, "user.password_reset", "user", user.id)
        out(f"Password updated for {user.email}. Existing sessions stay valid until they expire.")
    elif args.command == "set-role":
        if user.role == Role.ADMIN.value and args.role != Role.ADMIN.value and not _other_active_admins(db, user):
            raise CommandError("This is the last active admin. Make another account admin first.")
        record_audit(db, SYSTEM_ACTOR, "user.role_changed", "user", user.id,
                     before={"role": user.role}, after={"role": args.role})
        user.role = args.role
        out(f"{user.email} is now {args.role}.")
    elif args.command == "deactivate":
        if user.role == Role.ADMIN.value and not _other_active_admins(db, user):
            raise CommandError("This is the last active admin and can't be deactivated.")
        user.is_active = False
        record_audit(db, SYSTEM_ACTOR, "user.deactivated", "user", user.id)
        out(f"{user.email} can no longer sign in.")
    elif args.command == "activate":
        user.is_active = True
        record_audit(db, SYSTEM_ACTOR, "user.activated", "user", user.id)
        out(f"{user.email} can sign in again.")
    db.commit()


if __name__ == "__main__":
    raise SystemExit(main())
