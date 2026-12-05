"""Access tokens are stored Fernet-encrypted with TOKEN_ENCRYPTION_KEY."""
from cryptography.fernet import Fernet, InvalidToken

from .. import config


class CryptoUnavailable(RuntimeError):
    pass


def _fernet() -> Fernet:
    key = config.TOKEN_ENCRYPTION_KEY
    if not key:
        raise CryptoUnavailable("TOKEN_ENCRYPTION_KEY tanımlı değil; Meta token'ı saklanamaz.")
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError) as e:
        raise CryptoUnavailable("TOKEN_ENCRYPTION_KEY geçerli bir Fernet anahtarı değil.") from e


def encrypt(token: str) -> bytes:
    return _fernet().encrypt(token.encode())


def decrypt(blob: bytes) -> str:
    try:
        return _fernet().decrypt(bytes(blob)).decode()
    except InvalidToken as e:
        raise CryptoUnavailable("Saklanan Meta token'ı çözülemedi (anahtar değişmiş olabilir); hesabı yeniden bağlayın.") from e
