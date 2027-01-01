import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


class CredentialEncryptionError(RuntimeError):
    """Raised when encrypting or decrypting per-school secrets fails."""


def _get_fernet() -> Fernet:
    settings = get_settings()
    key = settings.credentials_encryption_key.strip()
    if not key:
        if settings.environment.lower() == "production":
            raise CredentialEncryptionError(
                "CREDENTIALS_ENCRYPTION_KEY is not configured. "
                'Generate one with: python -c "from cryptography.fernet import Fernet; '
                'print(Fernet.generate_key().decode())"'
            )
        # Local dev / test fallback derived deterministically from jwt_secret_key
        digest = hashlib.sha256(f"smartskuli-dev:{settings.jwt_secret_key}".encode()).digest()
        return Fernet(base64.urlsafe_b64encode(digest))
    try:
        return Fernet(key.encode("utf-8"))
    except Exception as exc:
        raise CredentialEncryptionError("Invalid CREDENTIALS_ENCRYPTION_KEY format") from exc


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a sensitive credential (e.g. per-school M-Pesa Daraja secret) for DB storage."""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a stored credential back to plaintext in memory only when needed."""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise CredentialEncryptionError(
            "Failed to decrypt credential (key mismatch or tampered)"
        ) from exc
