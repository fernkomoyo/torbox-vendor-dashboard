from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from app.services.crypto import CryptoConfigurationError, TokenCipher, TokenDecryptionError


def test_encrypt_decrypt_roundtrip() -> None:
    key = TokenCipher.generate_key()
    cipher = TokenCipher(key)
    secret = "tb_customer_api_token_123456"

    encrypted = cipher.encrypt(secret)
    assert encrypted != secret
    assert secret not in encrypted
    assert cipher.decrypt(encrypted) == secret


def test_wrong_key_raises_decryption_error() -> None:
    cipher_a = TokenCipher(Fernet.generate_key().decode())
    cipher_b = TokenCipher(Fernet.generate_key().decode())
    encrypted = cipher_a.encrypt("tb_secret")

    with pytest.raises(TokenDecryptionError):
        cipher_b.decrypt(encrypted)


def test_missing_or_invalid_key_raises_config_error() -> None:
    with pytest.raises(CryptoConfigurationError):
        TokenCipher("")
    with pytest.raises(CryptoConfigurationError):
        TokenCipher("not-a-valid-fernet-key")
