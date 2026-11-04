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


def administer(
    db,
    command: str,
    username: str,
    password: str | None = None,
    role: str = "viewer",
    display_name: str | None = None,
):
    username = username.strip().casefold()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,79}", username):
        raise ValueError("Usuario: 3 a 80 letras, numeros, punto, guion o subrayado.")
    if role not in {"viewer", "admin"}:
        raise ValueError("Rol no valido.")
    account = db.scalar(select(LocalAccount).where(LocalAccount.username == username))
    if command == "create":
        if account:
            raise ValueError("La cuenta ya existe.")
        actor = Actor(id=uuid4(), display_name=display_name or username)
        db.add(actor)
        db.flush()
        account = LocalAccount(
            actor_id=actor.id, username=username, role=role, password_hash="", active=True
        )
        db.add(account)
    elif not account:
        raise ValueError("Cuenta inexistente.")
    if command in {"create", "reset"}:
        if not password or not 12 <= len(password) <= 200:
            raise ValueError("Usa una contrasena de 12 a 200 caracteres.")
        account.password_hash = hasher.hash(password)
        account.failures = 0
        account.locked_until = None
    elif command == "disable":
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
    elif command == "enable":
        account.active = True
    db.flush()
    db.execute(delete(LoginSession).where(LoginSession.actor_id == account.actor_id))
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
                "username": username,
                "role": account.role,
                "via": "Windows administrative console",
            },
        )
    )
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
