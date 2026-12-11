"""Customer CSV import / export (Square's column names, so a Square or Clover export mostly just works)."""

import csv
import io
from datetime import date, datetime

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.csvsafe import SafeWriter, uncell
from app.modules.auth.models import User
from app.modules.customers.models import Customer, CustomerGroup, CustomerGroupMember
from app.modules.customers.schemas import CustomerIn, ImportResult
from app.modules.customers.service import set_marketing, show_phone

MAX_ROWS = 5000
MAX_ERRORS = 50
HEADER = [
    "First Name",
    "Last Name",
    "Phone Number",
    "Email Address",
    "Birthday",
    "Company Name",
    "Street Address 1",
    "Street Address 2",
    "City",
    "State",
    "Postal Code",
    "Groups",
    "Email Subscription",
    "SMS Subscription",
    "Tax Exempt",
    "Note",
    "Created",
]
# Other names people use for the same columns.
ALIASES = {
    "first name": "First Name",
    "given name": "First Name",
    "last name": "Last Name",
    "surname": "Last Name",
    "family name": "Last Name",
    "phone": "Phone Number",
    "phone number": "Phone Number",
    "mobile": "Phone Number",
    "email": "Email Address",
    "email address": "Email Address",
    "birthday": "Birthday",
    "date of birth": "Birthday",
    "dob": "Birthday",
    "company": "Company Name",
    "company name": "Company Name",
    "address": "Street Address 1",
    "street address 1": "Street Address 1",
    "address line 1": "Street Address 1",
    "street address 2": "Street Address 2",
    "address line 2": "Street Address 2",
    "city": "City",
    "state": "State",
    "postal code": "Postal Code",
    "zip": "Postal Code",
    "zip code": "Postal Code",
    "groups": "Groups",
    "email subscription": "Email Subscription",
    "email marketing": "Email Subscription",
    "sms subscription": "SMS Subscription",
    "sms marketing": "SMS Subscription",
    "tax exempt": "Tax Exempt",
    "note": "Note",
    "notes": "Note",
}
YES = {"yes", "y", "true", "1", "subscribed", "opted in"}
NO = {"no", "n", "false", "0", "unsubscribed", "opted out", "not subscribed"}


def _yes(c: bool) -> str:
    return "Yes" if c else "No"


async def export_csv(session: AsyncSession, user: User) -> str:
    groups = {
        g.id: g.name
        for g in await session.scalars(
            select(CustomerGroup).where(CustomerGroup.business_id == user.business_id)
        )
    }
    members: dict[object, list[str]] = {}
    for customer_id, group_id in await session.execute(
        select(CustomerGroupMember.customer_id, CustomerGroupMember.group_id).where(
            CustomerGroupMember.group_id.in_(groups)
        )
    ):
        members.setdefault(customer_id, []).append(groups[group_id])
    out = io.StringIO()
    writer = SafeWriter(out)
    writer.writerow(HEADER)
    rows = await session.scalars(
        select(Customer).where(Customer.business_id == user.business_id).order_by(Customer.created_at)
    )
    for c in rows:
        writer.writerow(
            [
                c.first_name or "",
                c.last_name or "",
                show_phone(c.phone) or "",
                c.email or "",
                c.birthday.isoformat() if c.birthday else "",
                c.company or "",
                c.address or "",
                c.address_line2 or "",
                c.city or "",
                c.state or "",
                c.postal_code or "",
                "; ".join(sorted(members.get(c.id, []), key=str.lower)),
                _yes(c.email_marketing),
                _yes(c.sms_marketing),
                _yes(c.tax_exempt),
                c.note or "",
                c.created_at.date().isoformat(),
            ]
        )
    return out.getvalue()


def _date(value: str) -> date | None:
    value = value.strip()
    if not value:
        return None
    for pattern in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y"):
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    raise ValueError("Birthday must look like 1990-04-25 or 04/25/1990")


def _flag(value: str, field: str) -> bool | None:
    value = value.strip().lower()
    if not value:
        return None
    if value in YES:
        return True
    if value in NO:
        return False
    raise ValueError(f"{field} must be yes or no")


def _message(exc: ValidationError) -> str:
    error = exc.errors()[0]
    field = ".".join(str(x) for x in error["loc"])
    text = str(error["msg"]).removeprefix("Value error, ")
    return f"{field}: {text}" if field else text


async def import_csv(session: AsyncSession, user: User, text: str) -> ImportResult:
    bid = user.business_id
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    if not reader.fieldnames:
        return ImportResult(created=0, updated=0, skipped=0, errors=["The file is empty."])
    columns = {name: ALIASES.get(name.strip().lower(), name.strip()) for name in reader.fieldnames}
    if not {"First Name", "Last Name", "Phone Number", "Email Address", "Company Name"} & set(
        columns.values()
    ):
        return ImportResult(
            created=0,
            updated=0,
            skipped=0,
            errors=["No name, phone or email column found. Use the template."],
        )
    try:
        rows = list(reader)
    except csv.Error:
        return ImportResult(created=0, updated=0, skipped=0, errors=["This file can't be read as CSV."])
    if len(rows) > MAX_ROWS:
        return ImportResult(created=0, updated=0, skipped=0, errors=[f"Up to {MAX_ROWS:,} rows at a time."])

    existing = list(await session.scalars(select(Customer).where(Customer.business_id == bid)))
    by_phone = {c.phone: c for c in existing if c.phone}
    by_email = {c.email: c for c in existing if c.email}
    groups = {
        g.name.lower(): g
        for g in await session.scalars(select(CustomerGroup).where(CustomerGroup.business_id == bid))
    }
    member_pairs = {
        (m.customer_id, m.group_id)
        for m in await session.scalars(
            select(CustomerGroupMember).where(
                CustomerGroupMember.group_id.in_([g.id for g in groups.values()])
            )
        )
    }
    created = updated = skipped = 0
    errors: list[str] = []

    for number, raw in enumerate(rows, start=2):
        row = {columns[k]: uncell((v or "").strip()) for k, v in raw.items() if k is not None}
        if not any(row.values()):
            continue
        try:
            email_flag = _flag(row.get("Email Subscription", ""), "Email Subscription")
            sms_flag = _flag(row.get("SMS Subscription", ""), "SMS Subscription")
            tax_flag = _flag(row.get("Tax Exempt", ""), "Tax Exempt")
            data = CustomerIn(
                first_name=row.get("First Name") or None,
                last_name=row.get("Last Name") or None,
                phone=row.get("Phone Number") or None,
                email=row.get("Email Address") or None,
                birthday=_date(row.get("Birthday", "")),
                company=row.get("Company Name") or None,
                address=row.get("Street Address 1") or None,
                address_line2=row.get("Street Address 2") or None,
                city=row.get("City") or None,
                state=row.get("State") or None,
                postal_code=row.get("Postal Code") or None,
                note=row.get("Note") or None,
                tax_exempt=bool(tax_flag),
                email_marketing=bool(email_flag) and bool(row.get("Email Address")),
                sms_marketing=bool(sms_flag) and bool(row.get("Phone Number")),
            )
        except ValidationError as exc:
            skipped += 1
            if len(errors) < MAX_ERRORS:
                errors.append(f"Row {number}: {_message(exc)}")
            continue
        except ValueError as exc:
            skipped += 1
            if len(errors) < MAX_ERRORS:
                errors.append(f"Row {number}: {exc}")
            continue

        c = (by_phone.get(data.phone) if data.phone else None) or (
            by_email.get(data.email) if data.email else None
        )
        other_phone = by_phone.get(data.phone) if data.phone else None
        other_email = by_email.get(data.email) if data.email else None
        if other_phone is not None and other_email is not None and other_phone is not other_email:
            skipped += 1
            if len(errors) < MAX_ERRORS:
                errors.append(f"Row {number}: phone and email belong to two different customers")
            continue
        if c is None:
            c = Customer(business_id=bid, source="import")
            session.add(c)
            created += 1
        else:
            updated += 1
        # Only filled-in cells change an existing customer.
        for field in (
            "first_name",
            "last_name",
            "phone",
            "email",
            "birthday",
            "company",
            "address",
            "address_line2",
            "city",
            "state",
            "postal_code",
            "note",
        ):
            value = getattr(data, field)
            if value is not None:
                setattr(c, field, value)
        if tax_flag is not None:
            c.tax_exempt = tax_flag
        set_marketing(
            c,
            email=c.email_marketing if email_flag is None else bool(email_flag and c.email),
            sms=c.sms_marketing if sms_flag is None else bool(sms_flag and c.phone),
        )
        if c.phone:
            by_phone[c.phone] = c
        if c.email:
            by_email[c.email] = c
        names = [n.strip() for n in row.get("Groups", "").replace(",", ";").split(";") if n.strip()]
        if names:
            await session.flush()
            for name in names[:20]:
                group = groups.get(name.lower())
                if group is None:
                    group = CustomerGroup(business_id=bid, name=name[:60])
                    session.add(group)
                    await session.flush()
                    groups[name.lower()] = group
                if (c.id, group.id) not in member_pairs:
                    session.add(CustomerGroupMember(customer_id=c.id, group_id=group.id))
                    member_pairs.add((c.id, group.id))
    await session.commit()
    return ImportResult(created=created, updated=updated, skipped=skipped, errors=errors)
