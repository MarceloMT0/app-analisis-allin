"""Local administrative tool; passwords are read from a hidden console prompt."""

import argparse
import getpass
import os
import re
from uuid import NAMESPACE_URL, uuid4, uuid5

from allin_persistence import Actor, AuditEvent
from allin_persistence.office_models import LocalAccount, LoginSession
from sqlalchemy import delete, select

from allin_api.auth import hasher
from allin_api.database import get_session_factory


def _validate_account_command(command, username, role):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,79}", username):
        raise ValueError("Usuario: 3 a 80 letras, numeros, punto, guion o subrayado.")
    if role not in {"viewer", "admin"}:
        raise ValueError("Rol no valido.")
    if command not in {"create", "reset", "disable", "enable"}:
        raise ValueError("Operacion de cuenta no valida.")


def _password_hash(password):
    if not password or not 12 <= len(password) <= 200:
        raise ValueError("Usa una contrasena de 12 a 200 caracteres.")
    return hasher.hash(password)


def _create_account(db, username, password, role, display_name):
    password_hash = _password_hash(password)
    actor = Actor(id=uuid4(), display_name=display_name or username)
    db.add(actor)
    db.flush()
    account = LocalAccount(
        actor_id=actor.id, username=username, role=role, password_hash=password_hash, active=True
    )
    db.add(account)
    return account


def _disable_account(db, account):
    if account.active and account.role == "admin":
        other = db.scalar(
            select(LocalAccount).where(
                LocalAccount.role == "admin",
                LocalAccount.active.is_(True),
                LocalAccount.actor_id != account.actor_id,
            )
        )
        if other is None:
            raise ValueError("No se puede desactivar al ultimo administrador.")
    account.active = False


def _audit_change(db, account, command):
    windows_user = os.environ.get("USERDOMAIN", "local") + "\\" + getpass.getuser()
    administrator_id = uuid5(NAMESPACE_URL, "appallin:windows-admin:" + windows_user.casefold())
    if db.get(Actor, administrator_id) is None:
        db.add(Actor(id=administrator_id, display_name="Administracion Windows: " + windows_user))
        db.flush()
    db.add(
        AuditEvent(
            actor_id=administrator_id,
            entity_type="local_account",
            entity_id=str(account.actor_id),
            action=f"local_cli_{command}",
            new_values={
                "username": account.username,
                "role": account.role,
                "via": "Windows administrative console",
            },
        )
    )


def administer(
    db,
    command: str,
    username: str,
    password: str | None = None,
    role: str = "viewer",
    display_name: str | None = None,
):
    username = username.strip().casefold()
    _validate_account_command(command, username, role)
    account = db.scalar(select(LocalAccount).where(LocalAccount.username == username))
    if command == "create":
        if account:
            raise ValueError("La cuenta ya existe.")
        account = _create_account(db, username, password, role, display_name)
    elif account is None:
        raise ValueError("Cuenta inexistente.")
    elif command == "reset":
        account.password_hash = _password_hash(password)
        account.failures = 0
        account.locked_until = None
    elif command == "disable":
        _disable_account(db, account)
    else:
        account.active = True
    db.flush()
    db.execute(delete(LoginSession).where(LoginSession.actor_id == account.actor_id))
    _audit_change(db, account, command)
    db.commit()


def main():
    parser = argparse.ArgumentParser(description="Administracion local de cuentas appAllin")
    parser.add_argument("command", choices=["list", "create", "reset", "disable", "enable"])
    parser.add_argument("username", nargs="?")
    parser.add_argument("--role", choices=["viewer", "admin"], default="viewer")
    args = parser.parse_args()
    with get_session_factory()() as db:
        if args.command == "list":
            for row in db.scalars(select(LocalAccount).order_by(LocalAccount.username)):
                print(f"{row.username}\t{row.role}\t{'activa' if row.active else 'inactiva'}")
            return
        if not args.username:
            parser.error("Falta el usuario")
        password = None
        if args.command in {"create", "reset"}:
            password = getpass.getpass("Contrasena (minimo 12 caracteres): ")
            if password != getpass.getpass("Repite la contrasena: "):
                raise SystemExit("No coinciden.")
        administer(db, args.command, args.username, password, args.role)
    print("Cuenta actualizada.")


if __name__ == "__main__":
    main()
