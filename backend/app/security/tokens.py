import hashlib
import secrets


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    # Tokens are long random values, so a fast hash is sufficient here.
    return hashlib.sha256(token.encode()).hexdigest()


def tokens_match(expected: str, given: str) -> bool:
    return secrets.compare_digest(expected.encode(), given.encode())
