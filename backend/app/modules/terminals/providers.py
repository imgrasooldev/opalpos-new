"""Card machine providers. Each one sends an amount to its machine and reads back the result.

- simulator: a pretend machine for trying OpalPOS out (and for tests). It answers after two
  seconds; amounts ending in .13 are declined and .14 get no answer, like processors' test cards.
- valor: Valor PayTech machines (PAX hardware) through Valor Connect (MQTT over mutual TLS).
  Waiting on Valor's message spec and OpalPOS's certificates, so it says it isn't ready yet.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import ValidationError

from app.core.errors import AppError
from app.modules.terminals.models import CardPayment, CardTerminal
from app.modules.terminals.schemas import ValorSettings


@dataclass
class Readiness:
    ready: bool
    note: str | None = None


class BaseProvider:
    key = ""
    name = ""

    def check_settings(self, settings: dict[str, str]) -> dict[str, str]:
        return {}

    def readiness(self, terminal: CardTerminal) -> Readiness:
        return Readiness(True)

    async def start(self, terminal: CardTerminal, payment: CardPayment) -> None:
        raise NotImplementedError

    async def refresh(self, terminal: CardTerminal | None, payment: CardPayment) -> None:
        """Look for the machine's answer while the payment is waiting."""

    async def cancel(self, terminal: CardTerminal | None, payment: CardPayment) -> None:
        payment.status = "cancelled"
        payment.message = "Cancelled on the register."

    async def void(self, terminal: CardTerminal | None, payment: CardPayment) -> None:
        raise NotImplementedError


def _done(payment: CardPayment, status: str, message: str, **fields: Any) -> None:
    payment.status = status
    payment.message = message
    payment.completed_at = datetime.now(UTC)
    for key, value in fields.items():
        setattr(payment, key, value)


class Simulator(BaseProvider):
    key = "simulator"
    name = "Test machine (simulator)"
    DELAY = timedelta(seconds=2)

    async def start(self, terminal: CardTerminal, payment: CardPayment) -> None:
        payment.raw = {"simulator": True}

    async def refresh(self, terminal: CardTerminal | None, payment: CardPayment) -> None:
        started = payment.created_at or datetime.now(UTC)
        if started.tzinfo is None:
            started = started.replace(tzinfo=UTC)
        if datetime.now(UTC) - started < self.DELAY:
            return
        cents = int((payment.amount * 100) % 100)
        if cents == 13:
            _done(payment, "declined", "Declined: insufficient funds (test card).")
        elif cents == 14:
            _done(payment, "failed", "No answer from the card machine (test).")
        else:
            code = f"{abs(hash(payment.id)) % 1_000_000:06d}"
            _done(
                payment,
                "approved",
                "Approved",
                card_brand="Visa",
                last4="4242",
                auth_code=code,
                reference=f"SIM-{payment.id.hex[:12].upper()}",
            )

    async def void(self, terminal: CardTerminal | None, payment: CardPayment) -> None:
        payment.status = "voided"
        payment.message = "Voided: the charge was taken back."


class Valor(BaseProvider):
    key = "valor"
    name = "Valor PayTech (PAX)"

    def check_settings(self, settings: dict[str, str]) -> dict[str, str]:
        try:
            return ValorSettings.model_validate(settings).model_dump()
        except ValidationError as error:
            raise AppError(
                422, "terminal_settings", "Valor needs the Channel ID and the machine's 10-digit EPI."
            ) from error

    def readiness(self, terminal: CardTerminal) -> Readiness:
        return Readiness(
            False,
            "Saved. Card payments on Valor machines switch on once OpalPOS finishes its Valor "
            "Connect setup; until then take the card on the machine and record it as Card.",
        )

    async def start(self, terminal: CardTerminal, payment: CardPayment) -> None:
        raise AppError(503, "terminal_not_ready", self.readiness(terminal).note or "Not ready yet.")


PROVIDERS: dict[str, BaseProvider] = {p.key: p for p in (Simulator(), Valor())}


def provider_of(key: str) -> BaseProvider:
    found = PROVIDERS.get(key)
    if found is None:
        raise AppError(422, "terminal_provider", "Unknown card machine provider.")
    return found
