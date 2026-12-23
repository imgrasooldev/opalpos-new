"""Which offers a cart gets, and how much each takes off. No database here.

Each item gets at most one offer. When several fit, the one that saves the customer most per item
wins, so "2 for $30" takes two of three vapes and "10% off" still covers the third.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.modules.offers.models import Offer

CENT = Decimal("0.01")
ZERO = Decimal(0)


def _cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class Item:
    price: Decimal
    quantity: Decimal
    # Places in the list of offers that cover it.
    offers: set[int]


@dataclass
class Deal:
    """One way to use an offer: what one round takes from each line and saves, and how many rounds fit."""

    offer: int
    takes: dict[int, Decimal]
    saves: Decimal
    rounds: Decimal

    @property
    def per_item(self) -> Decimal:
        return self.saves / sum(self.takes.values(), ZERO)


def runs_at(offer: Offer, local: datetime) -> bool:
    """On at this moment (the shop's local time)?"""
    if not offer.is_active:
        return False
    day, clock = local.date(), local.strftime("%H:%M")
    if offer.from_time and offer.to_time:
        if offer.from_time < offer.to_time:
            if not offer.from_time <= clock < offer.to_time:
                return False
        elif clock < offer.to_time:
            day -= timedelta(days=1)  # after midnight: still yesterday's happy hour
        elif clock < offer.from_time:
            return False
    if (offer.starts_on and day < offer.starts_on) or (offer.ends_on and day > offer.ends_on):
        return False
    return not offer.days or day.weekday() in offer.days


def _deals(place: int, offer: Offer, items: Sequence[Item], left: list[Decimal]) -> list[Deal]:
    mine = [i for i, item in enumerate(items) if place in item.offers and left[i] > 0 and item.price > 0]
    if offer.kind in ("percent", "amount"):
        return [
            Deal(
                place,
                {i: left[i]},
                left[i]
                * (
                    items[i].price * offer.value / 100
                    if offer.kind == "percent"
                    else min(offer.value, items[i].price)
                ),
                Decimal(1),
            )
            for i in mine
        ]
    # A group of whole items, dearest first.
    size = offer.buy_qty + (offer.get_qty if offer.kind == "buy_get" else 0)
    takes: dict[int, Decimal] = {}
    need = size
    for i in sorted(mine, key=lambda i: -items[i].price):
        count = min(int(left[i]), need)
        if count:
            takes[i] = Decimal(count)
            need -= count
        if not need:
            break
    if need:
        return []
    if offer.kind == "bundle":
        saves = sum((items[i].price * n for i, n in takes.items()), ZERO) - offer.value
    else:
        # The cheapest of the group are the ones given.
        saves, give = ZERO, Decimal(offer.get_qty)
        for i in reversed(list(takes)):
            n = min(takes[i], give)
            saves += items[i].price * n * offer.value / 100
            give -= n
    rounds = min(left[i] // n for i, n in takes.items())
    return [Deal(place, takes, saves, rounds)]


def apply(items: Sequence[Item], offers: Sequence[Offer]) -> dict[tuple[int, int], Decimal]:
    """Money off as {(line, offer): amount}."""
    left = [item.quantity for item in items]
    off: dict[tuple[int, int], Decimal] = {}
    while True:
        deals = [d for place, offer in enumerate(offers) for d in _deals(place, offer, items, left)]
        best = max(deals, key=lambda d: (d.per_item, -d.offer), default=None)
        if best is None or best.saves <= 0:
            return off
        # Shared over the items by price, so returning one of them gives back what was paid for it.
        worth = sum((items[i].price * n for i, n in best.takes.items()), ZERO)
        rest = total = _cents(best.saves * best.rounds)
        for at, (i, n) in enumerate(best.takes.items(), 1):
            share = rest if at == len(best.takes) else min(_cents(total * items[i].price * n / worth), rest)
            rest -= share
            if share:
                off[i, best.offer] = off.get((i, best.offer), ZERO) + share
            left[i] -= n * best.rounds
