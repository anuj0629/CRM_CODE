"""Command-line account management (python -m app.manage_users)."""

from __future__ import annotations

from app.manage_users import main
from app.models import AuditEvent, User
from app.services.users import authenticate
from tests.conftest import ADMIN, STAFF


def run(app, *argv, passwords=()):
    answers = iter(passwords)
    lines: list[str] = []
    code = main(list(argv), session_factory=app.state.session_factory, prompt=lambda _p: next(answers),
                out=lines.append)
    return code, "\n".join(lines)


def test_list_shows_accounts(app):
    code, text = run(app, "list")
    assert code == 0 and ADMIN[0] in text and STAFF[0] in text and "admin" in text


def test_set_password_changes_login(app, db):
    code, text = run(app, "set-password", ADMIN[0].upper(), passwords=["Brand-New-Pass-42"] * 2)
    assert code == 0 and "Password updated" in text
    assert authenticate(db, ADMIN[0], "Brand-New-Pass-42") is not None
    assert authenticate(db, ADMIN[0], ADMIN[1]) is None
    assert db.query(AuditEvent).filter_by(action="user.password_reset").count() == 1


def test_password_rules(app, db):
    assert run(app, "set-password", ADMIN[0], passwords=["short"])[0] == 1
    code, text = run(app, "set-password", ADMIN[0], passwords=["Long-Enough-1", "Different-22"])
    assert code == 1 and "do not match" in text
    assert authenticate(db, ADMIN[0], ADMIN[1]) is not None  # unchanged
    assert run(app, "set-password", "ghost@test.local", passwords=["Long-Enough-1"] * 2)[0] == 1


def test_add_user_and_duplicates(app, db):
    code, _ = run(app, "add", "Asha@Example.com", "--name", "Asha Rao", "--role", "staff",
                  passwords=["Asha-Pass-2026!"] * 2)
    assert code == 0
    user = authenticate(db, "asha@example.com", "Asha-Pass-2026!")
    assert user is not None and user.role == "staff" and user.full_name == "Asha Rao"
    code, text = run(app, "add", "asha@example.com", "--name", "Again", passwords=["Asha-Pass-2026!"] * 2)
    assert code == 1 and "already exists" in text
    assert run(app, "add", "not-an-email", "--name", "X", passwords=["Asha-Pass-2026!"] * 2)[0] == 1


def test_roles_and_deactivation_protect_last_admin(app, db):
    code, text = run(app, "deactivate", ADMIN[0])
    assert code == 1 and "last active admin" in text
    assert run(app, "set-role", ADMIN[0], "staff")[0] == 1
    assert run(app, "set-role", STAFF[0], "admin")[0] == 0
    assert run(app, "set-role", ADMIN[0], "staff")[0] == 0  # allowed now that another admin exists
    assert run(app, "deactivate", ADMIN[0])[0] == 0
    db.rollback()  # end the test session's read snapshot so it sees the command's commit
    assert authenticate(db, ADMIN[0], ADMIN[1]) is None  # deactivated accounts can't sign in
    assert run(app, "activate", ADMIN[0])[0] == 0
    db.rollback()
    assert authenticate(db, ADMIN[0], ADMIN[1]) is not None
    assert db.query(User).filter_by(email=STAFF[0]).one().role == "admin"
