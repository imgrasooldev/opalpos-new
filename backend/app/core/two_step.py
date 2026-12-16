"""Two-step login with an authenticator app (TOTP) and one-time recovery codes.

Shared by SaaS admins and shop accounts: anything with totp_secret, totp_enabled and
recovery_codes (sha256 hashes of the unused codes, one per line).
"""

import hashlib
import hmac
import re
import secrets
from typing import Protocol

import pyotp
import segno

RECOVERY_CODE_COUNT = 8


class HasTwoStep(Protocol):
    totp_secret: str | None
    totp_enabled: bool
    recovery_codes: str | None


def new_secret(account: HasTwoStep, name: str, issuer: str) -> tuple[str, str, str]:
    """A fresh secret (not on until a good code); returns (secret, otpauth uri, QR as inline SVG)."""
    account.totp_secret = pyotp.random_base32()
    uri = pyotp.TOTP(account.totp_secret).provisioning_uri(name=name, issuer_name=issuer)
    qr = segno.make(uri, error="m").svg_inline(scale=5, border=2, dark="#1d2144")
    return account.totp_secret, uri, qr


def check_code(account: HasTwoStep, code: str) -> bool:
    code = code.strip().replace(" ", "")
    if not account.totp_secret or not re.fullmatch(r"[0-9]{6}", code):
        return False
    return pyotp.TOTP(account.totp_secret).verify(code, valid_window=1)


def _hash_recovery(code: str) -> str:
    return hashlib.sha256(code.strip().lower().replace("-", "").encode()).hexdigest()


def use_recovery_code(account: HasTwoStep, code: str) -> bool:
    hashes = [line for line in (account.recovery_codes or "").splitlines() if line]
    wanted = _hash_recovery(code)
    for stored in hashes:
        if hmac.compare_digest(stored, wanted):
            hashes.remove(stored)
            account.recovery_codes = "\n".join(hashes)
            return True
    return False


def check_code_or_recovery(account: HasTwoStep, code: str) -> bool:
    return check_code(account, code) or use_recovery_code(account, code)


def new_recovery_codes(account: HasTwoStep) -> list[str]:
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    codes = []
    for _ in range(RECOVERY_CODE_COUNT):
        raw = "".join(secrets.choice(alphabet) for _ in range(8))
        codes.append(f"{raw[:4]}-{raw[4:]}")
    account.recovery_codes = "\n".join(_hash_recovery(c) for c in codes)
    return codes


def recovery_codes_left(account: HasTwoStep) -> int:
    return len([line for line in (account.recovery_codes or "").splitlines() if line])


def clear(account: HasTwoStep) -> None:
    account.totp_enabled = False
    account.totp_secret = None
    account.recovery_codes = None
