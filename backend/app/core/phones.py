"""Phone numbers for shops, owners and staff: US numbers as "(212) 555-0123", others as "+<digits>"."""

import re
from typing import Annotated

from pydantic import AfterValidator, Field

US_HINT = "Enter a 10-digit US phone number, e.g. (212) 555-0123."


def format_phone(value: str | None) -> str | None:
    """The one stored form of a phone number, or ValueError with a reason a person understands."""
    if value is None or not value.strip():
        return None
    text = value.strip()
    digits = re.sub(r"[^0-9]", "", text)
    if text.startswith("+") and not (text.startswith("+1") and len(digits) == 11):
        if not 8 <= len(digits) <= 15:
            raise ValueError("Enter a valid phone number: + country code, then 7 to 14 digits.")
        return "+" + digits
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] in "01" or digits[3] in "01":
        raise ValueError(US_HINT)
    return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"


def phone_variants(value: str) -> list[str]:
    """What a typed phone may be stored as (formatted now, as typed before), for log-in lookups."""
    try:
        formatted = format_phone(value)
    except ValueError:
        return [value]
    return [value] if formatted is None else list({value, formatted})


Phone = Annotated[str | None, Field(default=None, max_length=30), AfterValidator(format_phone)]
