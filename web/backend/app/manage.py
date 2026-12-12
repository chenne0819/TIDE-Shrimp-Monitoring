"""Manage local TIDE accounts from the backend environment."""
import argparse
from getpass import getpass

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from .config import Settings
from .database import AuthSession, User, init_database, make_engine, make_session_factory
from .services.auth import hash_password


def read_password():
    password = getpass("密碼：")
    if not 1 <= len(password) <= 1024:
        raise ValueError("密碼長度必須介於 1 到 1024 個字元。")
    if password != getpass("再次輸入密碼："):
        raise ValueError("兩次密碼不一致。")
    return hash_password(password)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("create-user", "set-password", "disable-user"):
        commands.add_parser(command).add_argument("username")
    commands.add_parser("list-users")
    args = parser.parse_args(argv)
    engine = make_engine(Settings.from_env().database_url)
    try:
        init_database(engine)
        with make_session_factory(engine).begin() as db:
            if args.command == "list-users":
                for name, disabled in db.execute(select(User.username, User.disabled).order_by(User.username)):
                    print(f"{name}\t{'已停用' if disabled else '啟用'}")
                return
            username = args.username.strip()
            if not 1 <= len(username) <= 80:
                parser.error("使用者名稱長度必須介於 1 到 80 個字元。")
            if args.command == "create-user":
                db.add(User(username=username, password_hash=read_password()))
                return
            user = db.scalar(select(User).where(User.username == username).with_for_update())
            if user is None:
                parser.error("找不到使用者。")
            if args.command == "set-password":
                user.password_hash = read_password()
            else:
                user.disabled = True
            db.flush()
            db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    except IntegrityError:
        parser.error("使用者名稱已存在。")
    except ValueError as exc:
        parser.error(str(exc))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
