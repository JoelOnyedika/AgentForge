import base64
from cryptography.fernet import Fernet
from fastapi import HTTPException
import hashlib, hmac, os, secrets  # noqa

def _scrypt(pw: str, salt: bytes) -> bytes:
    return hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1)

def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    return salt.hex() + ":" + _scrypt(pw, salt).hex()

def check_password(pw: str, stored: str) -> bool:
    salt, key = stored.split(":")
    return hmac.compare_digest(_scrypt(pw, bytes.fromhex(salt)).hex(), key)

def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

def new_token() -> str:
    return secrets.token_urlsafe(32)

def cipher() -> Fernet:
    secret = os.getenv("ENCRYPTION_KEY", "")
    if len(secret) < 32:
        raise HTTPException(503, "Server needs ENCRYPTION_KEY (32+ characters)")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))
