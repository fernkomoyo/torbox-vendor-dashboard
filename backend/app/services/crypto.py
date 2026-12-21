from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken


class CryptoConfigurationError(RuntimeError):
    """Raised when FERNET_ENCRYPTION_KEY is missing or malformed."""


class TokenDecryptionError(RuntimeError):
    """Raised when an encrypted customer token cannot be decrypted."""


class TokenCipher:
    """Encrypts and decrypts customer TorBox api_token values at rest using Fernet (AES-128-CBC + HMAC-SHA256)."""

    def __init__(self, fernet_key: str) -> None:
        key = (fernet_key or "").strip()
        if not key:
            raise CryptoConfigurationError(
                "FERNET_ENCRYPTION_KEY is not configured. Generate one with: "
                "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
            )
        try:
            self._fernet = Fernet(key.encode("utf-8"))
        except (ValueError, TypeError) as exc:
            raise CryptoConfigurationError(
                "FERNET_ENCRYPTION_KEY must be a valid URL-safe base64-encoded 32-byte Fernet key."
            ) from exc

    def encrypt(self, plaintext: str) -> str:
        if not plaintext:
            raise ValueError("Cannot encrypt an empty token.")
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        if not ciphertext:
            raise TokenDecryptionError("Stored ciphertext is empty.")
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise TokenDecryptionError(
                "Failed to decrypt stored TorBox API token. Check FERNET_ENCRYPTION_KEY."
            ) from exc

    @staticmethod
    def generate_key() -> str:
        return Fernet.generate_key().decode("utf-8")
