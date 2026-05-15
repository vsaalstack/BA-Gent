"""Password hashing with bcrypt (avoid passlib + bcrypt 5.x incompatibility)."""

import bcrypt

# Bcrypt truncates at 72 bytes; enforce clearly for API users.
_MAX_BYTES = 72


def hash_password(plain: str) -> str:
    raw = plain.encode("utf-8")
    if len(raw) > _MAX_BYTES:
        raise ValueError(f"Password must be at most {_MAX_BYTES} bytes when encoded as UTF-8")
    hashed = bcrypt.hashpw(raw, bcrypt.gensalt(rounds=12))
    return hashed.decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False
