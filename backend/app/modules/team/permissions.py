"""What a shop user may do. The owner may do everything; everyone else gets their role's permissions."""

from collections.abc import Awaitable, Callable

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.auth.models import Role, User
from app.modules.team.models import BusinessRole

# Module -> actions. A permission key is "<module>.<action>", e.g. "users.add".
# New modules (sales, products, ...) add their rows here.
MODULES: dict[str, tuple[str, list[str]]] = {
    "sales": ("Sales", ["sell", "discount", "refund", "view"]),
    "reports": ("Reports", ["view"]),
    "products": ("Items (products, categories, brands, price lists)", ["view", "add", "edit", "delete"]),
    "inventory": (
        "Inventory",
        ["view", "adjust", "transfer", "count", "expiry", "levels", "costs"],
    ),
    "purchases": ("Purchasing", ["view", "order", "receive", "suppliers"]),
    "customers": ("Customers (edit also exports the list)", ["view", "add", "edit", "delete"]),
    "registers": (
        "Registers & cash drawers (view = drawer history; edit = add and pair registers)",
        ["view", "edit"],
    ),
    "drawer": ("Cash drawer on a register (start / end, pay in / out)", ["use"]),
    "approvals": ("Manager approval (approve a cashier's action with their own PIN)", ["give"]),
    "timecards": ("Timecards (edit = fix clock times)", ["view", "edit"]),
    "pay": ("Pay rates (see and set hourly wages and shift pay)", ["view", "edit"]),
    "users": ("Users", ["view", "add", "edit", "delete"]),
    "roles": ("Roles", ["view", "add", "edit", "delete"]),
    "branches": ("Locations", ["add", "edit"]),
    "settings": ("Settings (business, taxes, receipts, payments)", ["edit"]),
    "billing": ("Plan & billing", ["view"]),
}

# What each action is called on the Roles screen (per module where the same word means more).
ACTION_LABELS: dict[str, str] = {
    "view": "View",
    "add": "Add",
    "edit": "Edit",
    "delete": "Delete",
    "use": "Use",
    "give": "Give",
    "adjust": "Adjust stock",
    "transfer": "Transfers",
    "count": "Stock counts",
    "expiry": "Write off expired",
    "levels": "Levels & alerts",
    "costs": "See costs",
    "order": "Create orders",
    "receive": "Receive stock",
    "suppliers": "Suppliers",
    "sell": "Make sales",
    "discount": "Give discounts",
    "refund": "Returns & refunds",
}

# A line under the module on the Roles screen.
HINTS: dict[str, str] = {
    "sales": "View: everyone's sales (without it, people see only their own). "
    "Without discounts or returns, a manager can approve with their PIN.",
    "reports": "Sales reports for the locations they work at. "
    "Cost and profit show only to people who can see costs.",
    "inventory": "Levels & alerts: alert, order-up-to and shelf amounts, expiry warning. "
    "See costs: item costs and stock value.",
    "purchases": "Create orders also makes them from low stock, and writes returns to suppliers and their "
    "credit. Receive stock adds what arrived, and takes off what goes back.",
}

ALL_PERMISSIONS = [f"{module}.{action}" for module, (_, actions) in MODULES.items() for action in actions]

# Every new shop starts with these; it can change or delete them.
DEFAULT_ROLES: list[tuple[str, list[str], bool]] = [
    (
        "Manager",
        [
            "sales.sell",
            "sales.discount",
            "sales.refund",
            "sales.view",
            "reports.view",
            "branches.edit",
            "users.view",
            "users.add",
            "products.view",
            "products.add",
            "products.edit",
            "inventory.view",
            "inventory.adjust",
            "inventory.transfer",
            "inventory.count",
            "inventory.expiry",
            "inventory.levels",
            "inventory.costs",
            "purchases.view",
            "purchases.order",
            "purchases.receive",
            "purchases.suppliers",
            "customers.view",
            "customers.add",
            "customers.edit",
            "registers.view",
            "drawer.use",
            "approvals.give",
            "timecards.view",
            "timecards.edit",
        ],
        False,
    ),
    (
        "Cashier",
        ["sales.sell", "products.view", "inventory.view", "customers.view", "customers.add", "drawer.use"],
        True,
    ),
]
# Set for everyone in with a PIN: no passwords, log-in emails or new password log-ins (see team.service).
PIN_SESSION_KEY = "pin_session"
# The owner after a PIN log-in: everything at the counter, nothing that runs the shop.
# Four digits can be seen over a shoulder, so the rest needs their password (see auth.deps).
OWNER_ON_REGISTER_KEY = "owner_on_register"
OWNER_ON_REGISTER = [
    "sales.sell",
    "sales.discount",
    "sales.refund",
    "sales.view",
    "products.view",
    "inventory.view",
    "customers.view",
    "customers.add",
    "registers.view",
    "drawer.use",
    "approvals.give",
    "timecards.view",
]
_LEGACY = {Role.Manager: DEFAULT_ROLES[0][1], Role.Cashier: DEFAULT_ROLES[1][1]}


def default_roles(business_id: object) -> list[BusinessRole]:
    return [
        BusinessRole(business_id=business_id, name=name, permissions=list(perms), pin_login=pin)
        for name, perms, pin in DEFAULT_ROLES
    ]


def needs_password_login(session: AsyncSession) -> None:
    """For what a 4-digit PIN, seen over a shoulder, must not open: refused unless they are in with
    their own password."""
    if session.info.get(PIN_SESSION_KEY):
        raise AppError(403, "own_login", "Log in with your password to do this.")


async def permissions_of(session: AsyncSession, user: User) -> list[str]:
    if user.role == Role.Owner:
        if session.info.get(OWNER_ON_REGISTER_KEY) == user.id:
            return list(OWNER_ON_REGISTER)
        return list(ALL_PERMISSIONS)
    if user.role_id is None:
        return list(_LEGACY.get(user.role, []))
    role = await session.get(BusinessRole, user.role_id)
    return [p for p in (role.permissions if role else []) if p in ALL_PERMISSIONS]


async def can(session: AsyncSession, user: User, permission: str) -> bool:
    return permission in await permissions_of(session, user)


def require_permission(permission: str) -> Callable[..., Awaitable[User]]:
    """Dependency: the current shop user must have this permission."""

    async def check(user: CurrentUser, session: SessionDep) -> User:
        if not await can(session, user, permission):
            raise AppError(403, "forbidden", "You don't have permission to do this.")
        return user

    return check


def allowed(permission: str) -> object:
    """Depends() for a route signature: Annotated[User, allowed("users.view")]."""
    return Depends(require_permission(permission))
