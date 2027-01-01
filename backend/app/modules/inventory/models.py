"""Stock on hand per variant per location, and every change to it (who, when, why)."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import AdminTempMixin, Base, IdMixin, TimestampMixin


class StockLevel(TimestampMixin, AdminTempMixin, Base):
    __tablename__ = "stock_levels"

    variant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("product_variants.id", ondelete="CASCADE"), primary_key=True
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("branches.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal(0))
    # This location's own reorder point and order-up-to level; empty = the item's reorder point.
    reorder_point: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    restock_to: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    # Where it sits at this location, e.g. "Rack 2 / Row 1 / Pos 3".
    bin_location: Mapped[str | None] = mapped_column(String(60))


class StockMovement(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """One change of stock. Sales, refunds, purchases and transfers will add their own reasons."""

    __tablename__ = "stock_movements"
    __table_args__ = (Index("ix_stock_movements_business_created", "business_id", "created_at"),)

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    variant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("product_variants.id", ondelete="CASCADE"), index=True
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    change: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    quantity_after: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    # initial | received | returned | recount | damaged | theft | lost | import
    # | transfer_out | transfer_in | count | purchase
    reason: Mapped[str] = mapped_column(String(20))
    # What one cost at that time, for stock that was lost or counted different (the loss report).
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    note: Mapped[str | None] = mapped_column(String(255))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class StockTransfer(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """Stock sent from one location to another: draft -> in_transit (left the sender) -> received.

    Sending takes the stock off the sender; receiving adds what actually arrived. A short delivery
    keeps the difference on the transfer (received_quantity < quantity), so it is never lost silently.
    """

    __tablename__ = "stock_transfers"
    __table_args__ = (UniqueConstraint("business_id", "number"),)

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    from_branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"))
    to_branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(
        String(12), default="draft"
    )  # draft | in_transit | received | cancelled
    note: Mapped[str | None] = mapped_column(String(255))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    sent_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StockTransferLine(IdMixin, AdminTempMixin, Base):
    __tablename__ = "stock_transfer_lines"
    __table_args__ = (UniqueConstraint("transfer_id", "variant_id"),)

    transfer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("stock_transfers.id", ondelete="CASCADE"), index=True
    )
    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("product_variants.id", ondelete="CASCADE"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    received_quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    # Expiry batches taken from the sender when sent: [{"expires_on", "lot_code", "quantity"}].
    lots: Mapped[list[dict[str, str | None]] | None] = mapped_column(JSON)


class StockCount(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """A stock count (cycle count) at one location: open -> done (counts applied) or cancelled.

    The expected figure is read when the count is applied, so sales made while counting are allowed for.
    """

    __tablename__ = "stock_counts"
    __table_args__ = (UniqueConstraint("business_id", "number"),)

    business_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(10), default="open")  # open | done | cancelled
    note: Mapped[str | None] = mapped_column(String(255))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    finished_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StockCountLine(IdMixin, AdminTempMixin, Base):
    __tablename__ = "stock_count_lines"
    __table_args__ = (UniqueConstraint("count_id", "variant_id"),)

    count_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_counts.id", ondelete="CASCADE"), index=True)
    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("product_variants.id", ondelete="CASCADE"))
    counted: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    # Filled when the count is applied: what the system had, so the variance stays on record.
    expected: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))


class StockLot(IdMixin, TimestampMixin, AdminTempMixin, Base):
    """A batch of one item at one location with an expiry date (e.g. e-liquid, pouches, edibles).

    Comes in with a purchase, a "received" adjustment or a transfer; stock that leaves is taken from the
    batch that expires first (FEFO). Stock with no expiry date entered simply has no batch.
    """

    __tablename__ = "stock_lots"
    __table_args__ = (Index("ix_stock_lots_business_expiry", "business_id", "expires_on"),)

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    variant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("product_variants.id", ondelete="CASCADE"), index=True
    )
    lot_code: Mapped[str | None] = mapped_column(String(60))
    expires_on: Mapped[date] = mapped_column(Date)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))  # still on hand from this batch
