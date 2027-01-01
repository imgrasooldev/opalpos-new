"""Import every model here so Alembic and create_all see the full schema."""

from app.core.database import Base
from app.modules.addons.models import Addon, BusinessAddon
from app.modules.admin.models import AdminAction, AdminResetCode, PlatformAdmin
from app.modules.auth.models import AuthThrottle, PasswordResetCode, RefreshToken, Role, User
from app.modules.billing.models import Invoice, Payment, Plan, SubscriptionEvent
from app.modules.business.models import Branch, Business
from app.modules.catalog.models import (
    Brand,
    Category,
    ItemLabel,
    ItemOption,
    Modifier,
    ModifierGroup,
    PriceList,
    PriceListPrice,
    Product,
    ProductBranch,
    ProductCategory,
    ProductLabel,
    ProductModifierGroup,
    SavedDiscount,
    Unit,
    Variant,
    VariantPack,
)
from app.modules.customers.models import Customer, CustomerGroup, CustomerGroupMember
from app.modules.feedback.models import ChangelogEntry, ChangelogSeen, NpsResponse
from app.modules.inventory.models import (
    StockCount,
    StockCountLine,
    StockLevel,
    StockLot,
    StockMovement,
    StockTransfer,
    StockTransferLine,
)
from app.modules.library.models import LibraryProduct, LibraryVariant
from app.modules.monitoring.models import ErrorEvent, ErrorFix, JobRun
from app.modules.notifications.models import Announcement, Notification
from app.modules.offers.models import Offer, SaleOffer
from app.modules.platform.models import FeatureFlag, FeatureFlagShop, PlatformSetting
from app.modules.privacy.models import DataRequest
from app.modules.purchasing.models import (
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
    SupplierCredit,
    SupplierReturn,
    SupplierReturnLine,
)
from app.modules.referrals.models import Referral, ReferralCode
from app.modules.registers.models import DrawerEvent, DrawerSession, Register, TimeEntry, UserBranch
from app.modules.rewards.models import RewardEntry
from app.modules.sales.models import HeldSale, Sale, SaleLine, SalePayment
from app.modules.shop_settings.models import ShopSettings, TaxRate, TaxRateBranch
from app.modules.staff.models import Department, Job, StaffMove, UserJob
from app.modules.support.models import Ticket, TicketMessage
from app.modules.team.models import BusinessRole, UserAdmin
from app.modules.terminals.models import CardPayment, CardTerminal

__all__ = [
    "Offer",
    "SaleOffer",
    "LibraryProduct",
    "LibraryVariant",
    "Addon",
    "BusinessAddon",
    "RewardEntry",
    "DataRequest",
    "Department",
    "Job",
    "UserJob",
    "StaffMove",
    "ChangelogEntry",
    "ChangelogSeen",
    "NpsResponse",
    "Referral",
    "ReferralCode",
    "AdminResetCode",
    "AuthThrottle",
    "DrawerEvent",
    "DrawerSession",
    "Register",
    "TimeEntry",
    "UserBranch",
    "Customer",
    "CustomerGroup",
    "CustomerGroupMember",
    "StockMovement",
    "StockCount",
    "StockCountLine",
    "StockTransfer",
    "StockTransferLine",
    "PurchaseOrder",
    "PurchaseOrderLine",
    "Supplier",
    "SupplierCredit",
    "SupplierReturn",
    "SupplierReturnLine",
    "StockLevel",
    "StockLot",
    "Variant",
    "VariantPack",
    "Unit",
    "ProductBranch",
    "Product",
    "PriceListPrice",
    "PriceList",
    "ItemLabel",
    "ItemOption",
    "Modifier",
    "ModifierGroup",
    "ProductCategory",
    "ProductLabel",
    "ProductModifierGroup",
    "SavedDiscount",
    "Category",
    "Brand",
    "AdminAction",
    "Announcement",
    "Base",
    "Branch",
    "BusinessRole",
    "Business",
    "ErrorEvent",
    "ErrorFix",
    "FeatureFlag",
    "FeatureFlagShop",
    "Invoice",
    "JobRun",
    "Notification",
    "PasswordResetCode",
    "Payment",
    "Plan",
    "PlatformSetting",
    "PlatformAdmin",
    "RefreshToken",
    "CardPayment",
    "CardTerminal",
    "HeldSale",
    "Sale",
    "SaleLine",
    "SalePayment",
    "ShopSettings",
    "SubscriptionEvent",
    "TaxRate",
    "TaxRateBranch",
    "Ticket",
    "TicketMessage",
    "Role",
    "User",
    "UserAdmin",
]
