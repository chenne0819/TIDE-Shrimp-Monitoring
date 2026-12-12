"""Local accounts, password verification and sliding database sessions."""
from collections import OrderedDict
from datetime import timedelta
import hashlib
import hmac
import math
import secrets
from threading import Lock
from time import monotonic

from sqlalchemy import delete, or_, select, update

from ..database import AuthSession, User, utcnow

# The format records the algorithm version and its work factors for future upgrades.
SCRYPT_N, SCRYPT_R, SCRYPT_P = 32768, 8, 1
_PREFIX = f"scrypt$v1${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}"
_DUMMY = f"{_PREFIX}${'00' * 16}${'00' * 64}"


def _derive(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R,
                          p=SCRYPT_P, maxmem=64 * 1024**2, dklen=64)


def hash_password(password):
    salt = secrets.token_bytes(16)
    return f"{_PREFIX}${salt.hex()}${_derive(password, salt).hex()}"


def verify_password(password, stored):
    prefix, salt, digest = stored.rsplit("$", 2)
    return prefix == _PREFIX and hmac.compare_digest(_derive(password, bytes.fromhex(salt)), bytes.fromhex(digest))


def token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class LoginThrottle:
    """Reserve attempts before hashing, including simultaneous requests for one key."""

    def __init__(self):
        self.attempts = OrderedDict()
        self.lock = Lock()

    def reserve(self, key):
        now = monotonic()
        with self.lock:
            count, previous, allowed = self.attempts.get(key, (0, 0, 0))
            if now < allowed:
                return math.ceil(allowed - now)
            count = 1 if now - previous >= 900 else min(count + 1, 12)
            delay = min(300, 2 ** (count - 3)) if count >= 3 else 0
            self.attempts[key] = (count, now, now + delay)
            self.attempts.move_to_end(key)
            if len(self.attempts) > 4096:
                self.attempts.popitem(last=False)
            return 0

    def clear(self, key):
        with self.lock:
            self.attempts.pop(key, None)


def login(db, username, password, hours, previous_token):
    user = db.scalar(select(User).where(User.username == username))
    # Missing and disabled accounts perform the same scrypt work as an active account.
    valid = verify_password(password, user.password_hash if user else _DUMMY)
    if not valid or user is None or user.disabled:
        return None
    # Serialize session issuance with a concurrent disable or password change,
    # including SQLite where SELECT FOR UPDATE has no effect.
    locked = db.execute(update(User).where(User.id == user.id, User.password_hash == user.password_hash,
                                          User.disabled.is_(False)).values(disabled=False))
    if not locked.rowcount:
        return None
    now = utcnow()
    obsolete = AuthSession.expires_at <= now
    if previous_token:
        obsolete = or_(obsolete, AuthSession.token_hash == token_hash(previous_token))
    db.execute(delete(AuthSession).where(obsolete))
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(token_hash=token_hash(token), user_id=user.id, created_at=now,
                       last_seen_at=now, expires_at=now + timedelta(hours=hours)))
    db.commit()
    return token


def refresh_session(factory, token, hours):
    now = utcnow()
    with factory.begin() as db:
        active_users = select(User.id).where(User.disabled.is_(False))
        user_id = db.scalar(update(AuthSession).where(
            AuthSession.token_hash == token_hash(token), AuthSession.expires_at > now,
            AuthSession.user_id.in_(active_users),
        ).values(last_seen_at=now, expires_at=now + timedelta(hours=hours)).returning(AuthSession.user_id))
        if user_id is not None:
            return db.scalar(select(User.username).where(User.id == user_id))
    return None


def revoke_session(db, token):
    db.execute(delete(AuthSession).where(AuthSession.token_hash == token_hash(token)))
    db.commit()
