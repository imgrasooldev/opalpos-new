# OpalPOS

New OpalPOS: FastAPI backend + Next.js web back office, run with Docker.

```
backend/   Python 3.14 · FastAPI · SQLAlchemy (async) · Alembic · Celery
web/       Next.js · TypeScript · Tailwind
infra/     Server compose file + deploy script (OVH server behind Ploi's Nginx)
.github/   CI: test, build Docker images (GHCR), deploy to staging
```

## Run locally

```bash
docker compose up --build
```

| Service | URL |
| --- | --- |
| Web | http://localhost:3000 |
| API docs (Swagger) | http://localhost:8000/docs (live: https://api.opalpossystems.com/docs, changes real shops) |
| Flower (jobs) | http://localhost:5555 |

Postgres (5432) and Redis (6379) are exposed on 127.0.0.1 only.

## Common commands

```bash
docker compose exec api pytest                                # backend tests
docker compose exec api alembic revision --autogenerate -m "…" # new migration
docker compose exec api alembic upgrade head                   # apply migrations
docker compose exec web npm run lint                           # web lint
docker compose exec api python -m app.cli create-admin --name "Admin" --email you@example.com --role super_admin  # SaaS admin (roles: super_admin, support, billing)
```

Web: shop owners use `/login` and `/dashboard`; the SaaS admin uses `/admin/login` and `/admin`.

## Server (production)

OVH VPS (Ubuntu 24.04), everything in Docker Compose under `/opt/opalpos`. Caddy in front makes and renews the
HTTPS certificates. `app.opalpossystems.com` → web, `api.opalpossystems.com` → API.

**First time**

1. DNS: `A app`, `A api` and `A *` → the server IP (the `*` record is for store subdomains later).
2. On the server: `sudo bash server-setup.sh "<admin public key>" "<GitHub deploy public key>"`. It installs
   Docker, a firewall (22/80/443 only), fail2ban, automatic security updates, swap, a `deploy` user, keys-only SSH
   and the nightly backup cron.
3. Put a filled `.env` (from `infra/.env.server.example`) in `/opt/opalpos`, owner `deploy`, `chmod 600`.
4. GitHub → Settings → Environments → `production`: secrets `DEPLOY_HOST`, `DEPLOY_USER` (`deploy`),
   `DEPLOY_SSH_KEY` (private key), `DEPLOY_KNOWN_HOSTS` (output of `ssh-keyscan <server ip>`).

**Every day**

- Push to `main` → CI (tests, lint, types, build) → images on GHCR → `deploy` workflow copies `infra/` files and
  runs `deploy.sh`: pull, migrate, restart, health check. An unhealthy release goes back to the previous one by itself.
- Go back by hand: Actions → deploy → Run workflow → `rollback` (or `./deploy.sh rollback` on the server).
  Migrations are not undone, so a migration must keep working with the previous code.
- Database backup every night at 03:30 UTC to `/opt/opalpos/backups` (14 days). Set up an rclone remote named
  `backup` (OVH Object Storage) to also copy them off the server. Restore steps are at the top of `backup.sh`.
- Releases are listed in `/opt/opalpos/releases.log`. Flower: `ssh -L 5555:127.0.0.1:5555 deploy@<server>`.

## API so far

In the Swagger page, the line next to an API comes from `app/core/api_purposes.py` and what a field means from the comment next to it in its schema class (`app/core/api_fields.py`); start a comment with "Internal:" to keep it out of the page.

Every JSON answer has the same four keys (`app/core/responses.py`, `app/core/errors.py`; also in the Swagger page):

```json
{ "success": true, "data": { }, "error": null, "meta": null }
{ "success": true, "data": [ ], "error": null, "meta": { "total": 120, "page": 1, "page_size": 25, "pages": 5 } }
{ "success": false, "data": null, "error": { "code": "bad_code", "message": "...", "details": [] }, "meta": null }
```

`code` is for programs and stays the same; `message` is for people. `validation_error` (422) lists each wrong field in
`details`. The HTTP status is right too (200, 201, 400, 401, 403, 404, 409, 422, 429, 500). With nothing to give
(log out, delete) `data` is null. Files (CSV, zip, SVG) come as they are. The web app unwraps the data in one place:
`web/src/lib/backend.ts`.

| Method | Path | |
| --- | --- | --- |
| GET | `/health` | API + database check |
| POST | `/api/v1/auth/register` | New business, main branch, owner; returns tokens |
| POST | `/api/v1/auth/login` | Username, email or phone + password; `store` (slug) limits it to that store's accounts |
| POST | `/api/v1/auth/refresh` | Rotates the refresh token. Parallel requests with the same token get the same new one for 30 s; then it is refused |
| POST | `/api/v1/auth/logout` | Revokes the refresh token |
| POST | `/api/v1/auth/password/forgot` | Email a 6-digit reset code (same answer for unknown accounts) |
| POST | `/api/v1/auth/password/reset` | New password with the code; signs out every device |
| GET | `/api/v1/auth/me` | Current user with `role_name`, `permissions`, `device_admin` (after a PIN switch); `admin_view` when a SaaS admin opened the shop |
| POST | `/api/v1/auth/pin` | 4-digit PIN switch on this device (needs the device's session); returns tokens for that person |
| POST | `/api/v1/auth/device-pin` | PIN log-in on a paired register (`X-Register-Token`): staff of its location, not the owner; no password log-in needed first |
| GET | `/api/v1/team/permissions` | Every permission a role can have, by module |
| GET / POST | `/api/v1/team/roles` | Shop's own roles (`roles.view` or `users.view`); add one (`roles.add`). `PATCH` / `DELETE .../{id}` |
| GET / POST | `/api/v1/team/users` | Shop's people with role, commission and assigned admins (`users.view`); add (`users.add`). `PATCH` / `DELETE .../{id}` |
| GET | `/api/v1/team/admins` | People a PIN user can be assigned to (password login) |
| GET | `/api/v1/subscription` | Shop's plan, trial days left, usage vs limits (works after the trial ended) |
| GET | `/api/v1/subscription/plans` | Plans a shop can choose |
| GET | `/api/v1/notifications` | Shop user's bell (latest 30 + unread count); `POST .../{id}/read`, `POST .../read-all` |
| GET / POST | `/api/v1/support/tickets` | Shop's support tickets; open one (works after the trial ended) |
| GET | `/api/v1/support/tickets/{id}` | One ticket with its conversation; `POST .../messages` to reply, `POST .../close` |
| GET / PATCH | `/api/v1/business` | Own business profile with `slug` and `store_url` (edit: `settings.edit`) |
| GET | `/api/v1/stores/{slug}` | Public: store name for its login page; 404 if no open store |
| GET | `/api/v1/stores/tls-check?domain=` | For Caddy: 200 only for a real, open store's address |
| GET / POST | `/api/v1/branches` | Branches (add: owner) |
| PATCH | `/api/v1/branches/{id}` | Name, address, phone, opening hours, open/close (`branches.edit`) |
| GET | `/api/v1/settings` | Receipt, numbering, payments, age check (+ notifications with `settings.edit`) |
| PUT | `/api/v1/settings/{section}` | Replace one section: receipt, numbering, payments, age_check, notifications |
| GET, POST | `/api/v1/taxes` | Tax rates (sales / excise); adding needs `settings.edit` |
| PATCH, DELETE | `/api/v1/taxes/{id}` | Change or delete a tax rate (`settings.edit`) |
| GET, POST | `/api/v1/categories`, `/brands`, `/units`, `/item-options`, `/price-lists` | Item library setup lists (`products.view`; add / change `products.edit`) |
| PATCH, DELETE | `/api/v1/{categories,brands,units,item-options,price-lists}/{id}` | Change (`products.edit`) or delete (`products.delete`) |
| GET, POST | `/api/v1/labels`, `/discounts` | Item labels; discounts the cashier picks by name (PATCH, DELETE with `/{id}`) |
| GET, POST | `/api/v1/modifier-groups` | Extras with prices, how many must / may be picked. `/{id}` GET, PATCH, DELETE; `/{id}/products` PUT; `/{id}/modifiers` POST, `/{id}/modifiers/{mid}` PATCH, DELETE |
| PUT | `/api/v1/categories/order`, `/modifier-groups/order` | The order they show in on the POS |
| PUT | `/api/v1/variants/{id}/availability` | Can it be sold now (`products.edit`) |
| GET | `/api/v1/products` | Items, 50 a page: search (name, SKU, barcode), category, brand, location, low / out of stock, no price, no barcode, archived, sort (also by what sold) |
| GET | `/api/v1/products/counts` | How many are low, sold out, without a price or without a barcode (same filters as the list) |
| GET | `/api/v1/reports/losses?from=&to=` | Damaged, stolen, lost and expired stock with its cost: per reason, item, category, location, person and day; count differences apart (`reports.view`) |
| GET | `/api/v1/products/sales?ids=` | Units sold in the last 30 days: total, per day and per variant (`reports.view`) |
| POST | `/api/v1/products` | Add an item with its variants (`products.add`) |
| GET, PUT, DELETE | `/api/v1/products/{id}` | One item; PUT sends the whole item (`products.edit`) |
| POST | `/api/v1/products/bulk` | Many items at once: archive, restore, delete, category, brand, price, age check, available, show on POS, labels, modifier groups, add to / remove from a location |
| GET, POST | `/api/v1/products/export`, `/api/v1/products/import` | CSV, one row per variant; import up to 5,000 rows |
| GET | `/api/v1/variants?search=` | Barcode / SKU scan or name search, with stock and price at a location |
| GET, PUT | `/api/v1/price-lists/{id}/prices` | A group's prices next to the normal ones; set some, null = normal again (`products.edit`) |
| POST | `/api/v1/price-lists/{id}/fill` | Set many prices on a list from the normal ones, e.g. 15% lower (`products.edit`) |
| POST | `/api/v1/variants/barcodes` | Make an in-store barcode for variants that have none (`products.edit`) |
| GET | `/api/v1/variants/prices?ids=&branch_id=` | Price of each variant at a location (for labels; later checkout) |
| GET | `/api/v1/inventory`, `/inventory/summary` | Stock per variant and location, low / out counts, stock value (`inventory.view`) |
| GET | `/api/v1/inventory/slow?days=60` | Items on the shelf with no sale for that many days, and the money stuck in them (`inventory.view`) |
| POST | `/api/v1/inventory/adjust` | Initial (starting stock), received, restock return, recount, damaged, theft, lost (`inventory.adjust`); per line a note and, for stock that comes in, its unit cost |
| GET, POST | `/api/v1/supplier-returns` | Goods sent back to a supplier (`purchases.view`; write `purchases.order`); `POST .../{id}/send` takes them off the stock and `.../cancel` puts them back (`purchases.receive`), `.../credit` notes what the supplier gives |
| GET, POST | `/api/v1/suppliers/{id}/credits` | What a supplier owes, and every change of it: from a return, added, used on an order, paid out; `DELETE /supplier-credits/{id}` undoes one |
| POST | `/api/v1/inventory/counts/{id}/scan` | Count one item: `code` adds 1 (a carton what it holds), or `variant_id`; `replace` sets the whole count; `code` + `variant_id` saves a new barcode on the item (`inventory.count`) |
| GET | `/api/v1/inventory/history` | Every stock change with who, where and why; of one variant (`variant_id`) or a whole item (`product_id`) |
| GET, POST | `/api/v1/customers` | Customers, 50 a page: search name / any part of the phone / email, group, consent, birthday month (`customers.view`; add `customers.add`) |
| GET, PUT, DELETE | `/api/v1/customers/{id}` | One customer (`customers.edit` / `customers.delete`) |
| POST | `/api/v1/customers/bulk` | Delete, add to / remove from a group |
| GET, POST | `/api/v1/customers/export`, `/api/v1/customers/import` | CSV with Square's column names (`customers.edit`) |
| GET, PUT | `/api/v1/customers/signup-form` | Public sign-up form on / off; `GET /customers/qr?url=` gives its QR code (SVG) |
| GET, POST | `/api/v1/registers` | Registers (shop devices) with paired device and open drawer (`registers.view`; add `registers.edit`, comes back with an activation code) |
| PATCH, DELETE | `/api/v1/registers/{id}` | Rename, move, turn off; `POST .../code` new activation code, `POST .../unpair`, `POST .../unlock` resets the wait after too many wrong PINs or activation codes |
| POST | `/api/v1/registers/activate` | Make this device a register with its activation code alone, no log-in; 10 wrong codes an hour lock the address. The owner is notified |
| GET | `/api/v1/registers/device` | Which register this device is, before anyone logged in (`X-Register-Token`) |
| POST | `/api/v1/registers/pair` | Make this device a register with a code (any shop user); returns the device token |
| GET | `/api/v1/register` | On a paired device (`X-Register-Token`): register, open drawer, may I work here, my clock |
| POST | `/api/v1/register/drawer/start`, `/move`, `/end` | Cash drawer: starting cash, pay in / out, end with counted cash (`drawer.use`) |
| POST | `/api/v1/register/clock` | Clock in / out here; clocking in at another location ends the open shift there |
| GET | `/api/v1/drawers`, `/api/v1/drawers/{id}` | Cash drawer history with expected, counted and difference (`registers.view`) |
| GET, PUT, DELETE | `/api/v1/timecards`, `/api/v1/timecards/{id}` | Shifts and hours; fix or delete (`timecards.view` / `timecards.edit`) |
| GET, POST, PATCH, DELETE | `/api/v1/customer-groups` | Customer groups |
| GET, POST | `/api/v1/stores/{slug}/join` | Public: the shop's sign-up form (21+, no login) |
| POST | `/api/v1/admin/auth/login` | SaaS admin login; 5 wrong passwords lock it for 15 min; returns `mfa_required` when two-step login is on |
| GET | `/api/v1/admin/auth/me` | Current admin |
| POST | `/api/v1/admin/auth/renew` | Newer token while the admin works: signed out after 2 idle hours, or 12 hours after the log-in |
| POST | `/api/v1/admin/auth/mfa` | Second step: 6-digit app code or a recovery code |
| POST | `/api/v1/admin/auth/password` | Change own password (signs out other sessions) |
| POST | `/api/v1/admin/auth/2fa/{setup,enable,disable,recovery-codes}` | Two-step login (authenticator app) |
| GET / POST | `/api/v1/admin/admins` | Admin team (super admin only) |
| PATCH | `/api/v1/admin/admins/{id}` | Change name, email, role or password, or turn an admin off (new email / password signs them out) |
| POST | `/api/v1/admin/admins/{id}/reset-2fa` | Reset two-step login for a lost phone |
| GET / POST | `/api/v1/admin/plans` | Plans with shop counts; add a plan (super / billing admin) |
| PATCH | `/api/v1/admin/plans/{id}` | Edit price, limits, hide or close a plan |
| PATCH | `/api/v1/admin/businesses/{id}/subscription` | Change plan, extend trial, set status |
| GET | `/api/v1/admin/notifications` | Admin's bell; `POST .../{id}/read`, `POST .../read-all` |
| GET / POST | `/api/v1/admin/announcements` | Sent announcements; send one to shops (support / super admin) |
| GET | `/api/v1/admin/tickets` | Tickets inbox: `status`, `mine`, `unassigned`, `search` (#number, subject, shop), counts per status |
| GET / PATCH | `/api/v1/admin/tickets/{id}` | Ticket with internal notes; change status, priority, assignee (support / super admin) |
| POST | `/api/v1/admin/tickets/{id}/messages` | Reply to the shop, or `internal: true` for a note only admins see |
| GET | `/api/v1/admin/tickets/assignees` | Admins a ticket can be given to |
| GET | `/api/v1/admin/reports` | MRR, ARR, churn and trial conversion by month (`months` 2-36), MRR per plan (billing / super admin) |
| GET | `/api/v1/admin/reports/export` | CSV download: `kind=months` (the month table) or `kind=shops` (every shop with plan and MRR) |
| GET | `/api/v1/admin/monitoring` | Health checks, last hour of traffic, background jobs, shop activity |
| GET | `/api/v1/admin/monitoring/errors` | Server errors grouped by cause (support / super admin) |
| GET | `/api/v1/admin/monitoring/errors/{fingerprint}` | Traceback and recent times of one error |
| POST | `/api/v1/admin/monitoring/errors/{fingerprint}/fixed` | Hide an error until it happens again |
| GET | `/api/v1/admin/stats` | Platform totals and 14-day sign-ups |
| GET | `/api/v1/admin/businesses` | Search, status filter, pages |
| POST | `/api/v1/admin/businesses` | Add a shop with its owner (support / super admin): free trial, main branch, store address from the name unless given |
| GET / PATCH / DELETE | `/api/v1/admin/businesses/{id}` | Details; edit or suspend/activate; delete |
| PATCH | `/api/v1/admin/businesses/{id}/owner` | Edit the owner |
| POST | `/api/v1/admin/businesses/{id}/owner/password` | Set a new owner password |
| DELETE | `/api/v1/admin/businesses/{id}/setup/registers/{register_id}` | Remove a register: deleted if never used, else unpaired and turned off so its sales and drawer history stay |
| POST | `/api/v1/admin/businesses/{id}/sign-out` | Sign everyone in the shop out |
| POST | `/api/v1/admin/businesses/{id}/open-as-owner` | 30-min owner session; rows made in it are deleted after 2 h (`ADMIN_TEMP_DATA_HOURS`) |
| GET | `/api/v1/admin/businesses/{id}/test-data` | How many rows admins added while open as owner are still there |
| DELETE | `/api/v1/admin/businesses/{id}/test-data` | Delete those rows now (support and super admins) |
| GET | `/api/v1/admin/businesses/{id}/activity` | What admins did to this business |
| GET / PATCH | `/api/v1/admin/settings` | Sign-ups on/off, trial days and plan, maintenance banner (change: super admin) |
| GET / POST | `/api/v1/admin/feature-flags` | Feature flags with their shops; add one (super admin) |
| PATCH / DELETE | `/api/v1/admin/feature-flags/{id}` | On for `everyone`, `nobody` or `selected` shops (`shop_ids`); delete |
| GET | `/api/v1/admin/audit-log` | Everything every admin did, 50 a page: `admin_id`, `action`, `business_id`, `scope=platform\|shops`, `q`, `since`, `until` (super admin) |
| GET | `/api/v1/admin/billing` | Owed, overdue and collected this month (billing / super admin) |
| GET / POST | `/api/v1/admin/billing/invoices` | Invoices: `status=open\|overdue\|paid\|void`, `business_id`, `q`; make one (no amount = plan price for the month) |
| POST | `/api/v1/admin/billing/invoices/run` | Invoice every paying shop for a `month` (`YYYY-MM`); shops already billed are skipped |
| POST | `/api/v1/admin/billing/invoices/{id}/void` | Void an invoice with no payments |
| GET / POST | `/api/v1/admin/billing/payments` | Payments; record one (card, ACH, check, cash, other), optionally for an invoice |
| DELETE | `/api/v1/admin/billing/payments/{id}` | Undo a payment recorded by mistake (super admin) |
| GET | `/api/v1/platform/plans` | Public: plans to choose from when signing up, and the trial length |
| GET | `/api/v1/platform/status` | Public: are sign-ups open, and the maintenance banner |
| GET | `/api/v1/features` | Shop: keys of the feature flags that are on for this shop |
| GET | `/api/v1/subscription/invoices` | Shop owner: their invoices from OpalPOS |
| GET | `/api/v1/business/export` | Shop owner: the shop's data as a ZIP of CSV files (works after the plan ended) |
| GET | `/api/v1/admin/search?q=` | Header search: shops, people, invoices (billing / super admin) and tickets, 5 of each |
| GET | `/api/v1/admin/shop-health` | Trialing and paying shops by health score, worst first: `level=high\|medium\|healthy`, `q`, `page` |
| GET | `/api/v1/admin/emails` | Email log, 50 a page: `status=sent\|failed\|not_sent`, `q`; mail server set-up (support / super admin) |
| POST | `/api/v1/admin/emails/test` | Send a test email now and return how it went (super admin) |
| GET / POST | `/api/v1/admin/tickets/replies` | Ready replies; add one (support / super admin). `PATCH` / `DELETE .../{id}` |
| GET | `/api/v1/admin/businesses/{id}/export` | The shop's data as a ZIP, with internal ticket notes (support / super admin) |
| POST / DELETE | `/api/v1/admin/businesses/{id}/deletion` | Delete the shop after `days` (default 30), or cancel that (super admin) |

## Email

All emails (password reset codes, trial and overdue-bill reminders, ticket replies, announcements) go out by SMTP:
`SMTP_HOST`, `SMTP_PORT` (587 = STARTTLS, 465 = SSL), `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS`
in the server's `/opt/opalpos/.env`; restart the stack after changing them. With no `SMTP_HOST` nothing is sent.

*Admin → Emails* (support and super admins) lists every email the app tried to send: to, subject, and **sent**
(the mail server accepted it), **failed** (with the server's error) or **not sent** (no SMTP settings). The body is
never stored, because it can hold a reset code. Rows are deleted after 90 days. Super admins can send a test email
from that page to check the settings.

## Rules for new business data

Every new table of shop data (products, sales, customers…) must use `AdminTempMixin`, so rows a
SaaS admin creates while "opened as owner" are removed by the clean-up job.

Admin roles: **super admin** (everything, incl. the admin team and deleting businesses), **support** (edit shops, reset passwords, open as owner), **billing** (plans, subscriptions, invoices and payments; view only for shops). Every admin should turn on two-step login under *My account*.

### Plans and free trial

- The plan is picked while the shop is set up: owners choose one of the public plans as the second step of the
  sign-up page, admins in *Set up business* (hidden plans too). Plans too small for the stores entered can't be picked
  there, and one with room is picked by itself. The free trial then runs on that plan.
- New sign-ups get a **14-day free trial**, on the **Growth** plan when none was picked. Change both under *Admin → Settings*
  (`TRIAL_DAYS` and `TRIAL_PLAN_CODE` are only the defaults until an admin saves something).
- Default plans (Starter $29, Growth $59, Pro $99) are created the first time plans are needed; edit them under
  *Admin → Plans*. A limit left empty means unlimited.
- Limits are checked with `billing.service.check_limit(session, business_id, "branches" | "users" | "products")`.
  Call it before creating any limited thing (products in milestone 3, staff accounts later).
- A shop on a plan that costs **$0** is never blocked by the end of its trial: it becomes *Paying* with nothing to pay,
  and only the add-ons it did not turn on stop.
- When any other trial ends (hourly `expire_trials` job, or straight away on the next request) the shop gets HTTP 402
  `trial_ended` on everything except `/auth/me` and `/subscription*`, and the web app shows a "choose a plan" screen.
  An admin can extend the trial or set the shop to *Paying* on the business page. Online payment (Stripe) comes later.
- Shops made before plans existed are *Paying* with no plan, which means no limits.

### Notifications

The bell in the header (shop app and admin) checks every minute. `app.modules.notifications.service` has
`notify_users`, `notify_owners` and `notify_admins`; pass `key=` to send something only once per person, and
`email=True` with an `Outbox` to email too (sent after the commit). Sent today:

| Who | When | Email |
|---|---|---|
| Shop owners | trial ends in 3 days or less, trial ended, plan changed by an admin, announcements | trial ones yes; announcements if chosen |
| All admins | new shop signed up | no |
| Super + billing admins | a trial ended | no |
| Super + support admins | a new kind of server error (once a day each) | no |
| Shop user who opened a ticket | admin replied, ticket closed by an admin | reply yes |
| Super + support admins (or the assignee) | new ticket, shop replied | no |
| An admin | a ticket was assigned to them | no |

Read notifications are deleted after 90 days.

### Support tickets

Shops open tickets under *Help & support* (also after the trial ended); admins answer under *Admin → Support
tickets*. Status: **open** = needs an admin reply, **waiting** = admin replied, **closed**. A shop reply opens the
ticket again; the first admin to reply gets it assigned. Internal notes are never shown to the shop. Numbers start
at #1001.

### Store addresses

Every shop gets its own address, made from its name when it signs up: *Cloud Nine Smoke Shop* →
`https://cloud-nine-smoke-shop.opalpossystems.com` (a number is added if the name is taken; names like `app`, `api`,
`www`, `mail` are never used). Nothing to do by hand:

- DNS: one wildcard A record `*` → server IP (plus `app` and `api`).
- Caddy gets an HTTPS certificate the first time a store address is opened, after `/stores/tls-check` says the store
  exists and is not suspended.
- On a store address the web app shows that store's login, and only its accounts can log in; `/`, `/register` and
  `/admin` go to the store login.
- Super admins can change the address under *Admin → Businesses → shop* (the old link stops working). Owners see
  theirs under *Settings → Business*.
- Settings: `STORE_DOMAIN` (API, web and Caddy). Locally `STORE_DOMAIN=localhost` and
  `STORE_URL_FORMAT=http://{slug}.localhost:3000` make `http://<slug>.localhost:3000` work in Chrome.
- Let's Encrypt gives at most 50 new certificates a week per domain; past that, switch to one wildcard certificate (DNS
  challenge).

### Reports

*Admin → Reports* (billing and super admins). Every change to a shop's subscription (trial, plan, status,
suspend, delete) writes a row to `subscription_events` with the shop's MRR before and after. The report replays
those rows month by month (UTC): new, expansion, contraction, churned and reactivation MRR, sign-ups, trial
conversion (converted / (converted + trials that ended unpaid)) and churn (shops that stopped paying / paying shops
at the start of the month). A shop's MRR is its plan price while it is active or past due and not suspended.
Migration 0011 adds one starting row per existing shop. Both tables download as CSV. Charts: MRR by month,
MRR gained vs lost, sign-ups vs new paying shops, trial conversion and churn by month. The dashboard shows shops per
plan status; *Billing* shows billed vs collected (6 months) and overdue money by age. Chart pieces live in
`web/src/components/charts.tsx`.

### Billing (manual)

*Admin → Billing* (billing and super admins). No card processing yet: the team writes invoices and records money
that came in by card, ACH, check or cash.

- **Bill a month** makes one invoice at the plan price for every shop that is *Paying* or *Payment due* on a paid
  plan. Run it again any time: shops already billed for that month are skipped (a voided invoice frees the month).
- **New invoice** for one shop: empty amount = the shop's plan price for this month; any amount for one-off charges.
- **Record payment**, for an invoice or as account credit. An invoice is *paid* once payments cover it; *overdue*
  means open after its due date. A paid-up shop that was *Payment due* goes back to *Paying*.
- Shop owners get a notification for each invoice and payment, and see their invoices under *Plan & billing*.
- Invoice numbers start at INV-1001. Only super admins can remove a payment (it re-opens the invoice).
- Stripe can be added on top later: a Stripe payment becomes one more `payments` row.
- **Overdue bills** (hourly `enforce_overdue` job; days set under *Admin → Settings → Sign-ups & trial*): an open
  invoice *3 days* past its due date makes a *Paying* shop **Payment due** (the shop still works) and emails the
  owner; reminders follow at 7 and 14 days late and a last notice a week before blocking. At *30 days* late the shop
  becomes **Blocked: unpaid** (HTTP 402 `subscription_unpaid`, like an ended trial) and super + billing admins are
  told. Recording the payment opens the shop again straight away. Each email goes once per invoice and step.

### Platform settings, feature flags and audit log

*Admin → Settings* (everyone can look, only super admins change):

- **Sign-ups & trial:** pause new sign-ups (the sign-up page says so; admins can still add businesses), trial length
  and trial plan for new sign-ups.
- **Maintenance banner:** a message across the top of every shop's screens (info, heads-up or outage; outage can't
  be hidden by the shop).
- **Feature flags:** a key such as `loyalty_points` that is on for every shop, no shop or only picked shops. The web
  app reads `GET /features`; on the API use `platform.service.shop_features(session, business_id)`.

*Admin → Audit log* (super admins): every row of `admin_actions`, both shop actions and platform actions (admin
sign-ins, team changes, plans, announcements, settings, flags, invoices and payments), with filters. New admin
features should call `app.modules.admin.audit.audit(session, admin, "action", "detail", business=None)`.

### Search, shop health, ready replies and shop data

- **Search** (header box, `Ctrl K`): shops by name, web address, email or phone; people by name, username, email
  or phone (any phone format); invoices by number (billing and super admins); tickets by `#number` or subject.
- **Shop health** (*Admin → Shop health*, and "Shops at risk" on the dashboard): every trialing or paying shop gets
  a score out of 100 from the last 14 days: how recently it was used (40), on how many days (30), how many of its
  people use it (15), more than one account (15); minus an overdue bill (15) and open tickets (5 each, up to 10).
  Below 40 is *at risk*, below 65 *watch*. Use comes from sign-in tokens (one every ~15 minutes of use). The reasons
  are listed so support knows what to talk about. Add sales to `app/modules/admin/health.py` once the POS sells.
- **Ticket reply targets** by priority: urgent 2 h, high 8 h, normal 24 h, low 48 h, counted from the shop's last
  message while the ticket is *open*. The inbox has a *Late* tab, shows "Reply in 3 h" / "Late by 6 h", and lists
  open tickets longest wait first. Change the hours in `SLA_HOURS` (`app/modules/support/service.py`).
- **Ready replies** (*Support tickets → Ready replies*): answers the team picks in the reply box. `{name}` (who
  opened the ticket), `{shop}` and `{me}` are filled in.
- **Shop data:** owners download everything as a ZIP of CSV files under *Settings → Business* or *Plan & billing*
  (also when the plan has ended); admins from the business page. No passwords, PINs or tokens are in it; internal
  ticket notes only in the admin copy. For a closing shop a super admin picks **Delete in 30 days**: the owner is
  emailed with the date, the admin can cancel until then, and the daily `delete_closed_shops` job deletes the shop,
  its staff, branches, tickets and notifications. OpalPOS invoices, payments, plan history and the audit log stay,
  with the shop's name. **Delete business** still deletes straight away.

### User management (shop)

*User management → Users / Roles* in the shop menu.

- **Roles** belong to the shop: a name, permissions (module × view / add / edit / delete, listed in
  `app/modules/team/permissions.py`, `MODULES`) and **PIN login only**. New shops get *Manager* (password) and
  *Cashier* (PIN). The owner has every permission and no role. Nobody can give a role or a person more permissions
  than they have; nobody changes their own role. Add each new module's permissions to `MODULES` and check them with
  `allowed("<module>.<action>")` in its routes.
- **Users**: username, name, email, phone, role, sales commission (%), password (password roles), 4-digit PIN
  (required for everyone except the owner, so a manager can work on a POS device with their PIN and their role's
  permissions) and *assigned admins*. **Active / Inactive**: a switch in the Status column (and All / Active /
  Inactive filter); inactive people are signed out everywhere, can't log in or use their PIN, and stay in the list.
  The owner and your own account can't be turned off. Changing someone's role also signs them out. The plan's user
  limit counts active people.
- **Registers need no password**: a device is set up at `/activate` with its code (24 hours from Settings, 7 days when
  OpalPOS prints it) and shows a PIN screen from then on. Everyone who works at its location comes in with their PIN,
  except the owner. Unpairing the register, or using a new code, ends its log-ins at once.
- **PIN switch** (*Switch user* in the header): an admin logs in with a password on a shop device; then a PIN person
  comes in with their PIN if that admin is one of their assigned admins (the owner's devices let anyone in). Anyone
  with a PIN, the admin included, can switch back to themself. The session remembers who opened the device. PINs are
  unique within a shop and stored as an HMAC; 5 wrong PINs lock the device's PIN pad for 5 minutes. PIN people can't
  log in with a password.

### Shop settings

*Settings* in the shop menu: one page with a side list of sections and a settings search, built like Square /
Clover. Everything needs `settings.edit` to change (locations: `branches.add` / `branches.edit`).

- **Business**: name, legal name, logo (PNG / JPG / WebP under 300 KB, kept as a data URL), EIN, website,
  address, time zone, date and time format, fiscal year start, week start.
- **Locations** (`/branches`): street, city, state, ZIP, phone and opening hours for each day.
- **Taxes** (`/taxes`): sales tax (percent) and excise tax (percent, per item or per ml of e-liquid), price
  includes tax or not, all locations or chosen ones.
- **Receipts & numbers**, **Payments**, **Age verification**, **Notifications**: JSON sections in `shop_settings`,
  checked by `app/modules/shop_settings/schemas.py`; every field has a default, so a new shop needs no saving.
  `GET /settings` returns all of them (notification emails only to `settings.edit`); `PUT /settings/{section}`
  replaces one. Sales, the POS and stock will read these when they are built.
- Not copied from the old POS on purpose: per-shop SMTP / SMS / payment keys (the platform sends email; card payments
  will come through a proper integration), theme and table-size options, empty "custom field 1–10" slots.

### Items and inventory

*Items* and *Inventory* in the shop menu, built like Square's item library.

- **Items** have one or more **variants** (Flavor × Nicotine, up to 3 options). Price, cost, SKU, barcode, e-liquid ml
  (for per-ml excise tax), low-stock alert and stock belong to the variant. An item with no options has one variant.
  SKU and barcode are unique in the shop; "New" makes an in-store EAN-13 starting with 2.
- Per item: category (one level of sub-categories), brand, unit (Piece / ml / g / oz are made for every shop; decimals
  only where the unit allows them), picture (made small in the browser: 600 px and a 96 px thumbnail), age restricted
  (on by default), track stock, taxes (all / some / none), locations, active (archive instead of delete keeps history).
- **Adding an item** is one page and one Save: name, single or with variations, prices and the quantity at each
  location (with more than three, one location at a time). Several names typed in one row ("Mango, Mint, Grape") make a
  row each. The page is cards
  (basic details, price, barcode, stock by store or the table of variations; picture and settings at the side) with
  small boxes (`.dense` in `globals.css`; normal size on phones). Save is in the title bar; a bar at the bottom shows
  only once that is out of sight. Modifiers, labels, selling price groups and the description are tabs under "More details".
  Long lists scroll inside their own box. Stock that comes in later:
  `/items/{id}/stock` (quantity, unit cost, note); unit cost follows the purchase order rule, the average with what was
  on hand.
- **Age check** on the item covers all its variants; `product_variants.age_restricted` asks for only that one. A
  variant's own `image` / `thumbnail` come before the item's.
- **Packs and more barcodes**: `variant_packs` (migration 0057), `packs` on a variant in the API. `units` > 1 is a carton
  of that many, `units` 1 another barcode of the same item. Stock, prices and sales stay in single units:
  `GET /variants` says which pack was scanned (`pack`), and the POS adds `pack.units`. A carton price is an offer
  ("10 for $90"). A purchase order line can have a `pack` (name, units, cost of one); its `quantity` is still in singles.
  A barcode is used once per shop, by an item or a pack.
- **What to order** (`/purchases/restock`, `GET /purchase-orders/forecast`, `purchasing/forecast.py`): items that won't last
  the days picked (`cover`, 14) at the speed of the last `days` (30), and items at their reorder point. Speed = sold less
  returned / days in stock, never over less than 7 days; on order, on drafts and in transit is taken off. The page makes
  one draft purchase order per supplier, by the carton where an item has one.
- **Returns to suppliers** (`purchasing/returns.py`, migration 0060, no page yet): draft, sent, credited, or cancelled. With an
  `order_id`, no more goes back than was received on it, at that order's prices. Credit is a list of changes
  (`supplier_credits`), its sum is the balance; it never goes below zero. An item's average cost doesn't change.
- **Loss report** (`GET /reports/losses`, `reports/losses.py`, no page yet): reads the reasons in `stock_movements`. Since migration
  0061 a loss keeps what the item cost at that time (`unit_cost`); older ones use today's cost.
- **Slow stock** (`GET /inventory/slow`, `inventory/slow.py`, no page yet): in stock, and neither sold nor come in (or back in
  after being out) for `days`. For the whole shop, a transfer between its own locations is not stock coming in.
- **Counting with a phone** (`/inventory/counts/{id}/scan`): the camera is read in the browser by `zxing-wasm`, served from
  our own site. A UPC matches as 12 digits, 13 with a 0 in front, or the small 8-digit one (`barcodes.same`).
- **Scan of an unknown barcode** (web: the register, purchase orders, counts, transfers, adjust stock): people who may add
  products get a short form (`new-item.tsx`: name, price, cost, category) and the new item goes straight on the page.
  If an archived or hidden item has the barcode, it says which one.
- **Modifier groups** (extras such as coal, at a price) sit on items; the POS asks for the required ones. A sale line
  keeps the names and prices it was sold with. Offers count on the item's own price, without the extras.
- **Price type**: fixed, variable (typed at checkout) or per unit. Also per item: receipt name, more categories,
  labels, show on POS, available, unavailable when out of stock, minimum age, not revenue (gift cards), POS colour.
- **Selling price groups** (`price_lists`, e.g. Wholesale, Premium): an optional price per variant. A location can sell at a list's prices
  (Settings → Locations → "Prices at this location", `branches.price_list_id`, migration 0020), e.g. a store in a
  pricier area; items not on the list keep their own price, and a list that is switched off is ignored. Use
  `app.modules.catalog.pricing.location_prices` for the price at a location. At checkout a customer's
  own list (Wholesale) comes first, then the lists of their groups (`customer_groups.price_list_id`, migration 0059;
  the lowest price when several have the item), then the location's: `pricing.customer_prices`. "Set prices" fills a
  list from the normal prices, e.g. 15% lower.
- **Stock** lives in `stock_levels` (variant × location) and only changes through
  `app.modules.inventory.service.change_stock`, which also writes `stock_movements` (who, when, why, quantity after).
  Sales, refunds, purchases and transfers must use it too. Stock may go below zero.
- **Import / export**: CSV with `Item name, Option 1 name, Option 1 value, …, SKU, Barcode, More barcodes, Packs, Price, Cost, Category,
  Brand, Unit, Reorder point, E-liquid ml, Age restricted, Track stock, Active, Alternate
  name, More categories, Labels, Modifier groups, Price type, Show on POS, Available, Automatic availability, Revenue,
  Minimum age, Colour` and `Stock: <location>` columns
  (or one `Stock` column for a chosen location). A known SKU / barcode updates that variant; other rows with the same
  name become one new item. Missing categories, brands and units are made.
- **Print labels**: Code 128 barcodes drawn in the browser (`web/src/lib/barcode.ts`, no outside library) on thermal
  rolls (2 × 1, 2.25 × 1.25 in, Dymo 30252) or Avery 5160 sheets.
- **Permissions**: `products.view / add / edit / delete` and `inventory.view / edit`. Costs and stock value at cost are
  only shown to people with `products.edit`. New shops' Manager gets items and stock; Cashier can view them
  (migration 0019 added the same to existing shops' Manager and Cashier roles). The plan's item limit counts active
  items.

### Customers

*Customers* in the shop menu (Customer list, Groups, Sign-up form), like Square's customer directory.

- A customer needs only one of name, phone, email or company (a quick add at checkout is just a phone number).
  US phones are kept as 10 digits; phone and email are unique per shop. Birthday, address, company, note, groups,
  a price list (e.g. Wholesale, used at checkout before the location's list), tax exempt with certificate number.
- **Message consent**: SMS and email marketing are separate yes / no with the time they last changed
  (`marketing_updated_at`), as US texting rules (TCPA) need proof of consent. SMS needs a phone; email needs an email.
- **Ways to get customer details**: phone number at checkout (with the POS); **Scan ID** in Add customer reads the
  PDF417 barcode on the back of a US / Canadian driver's license (AAMVA, `web/src/lib/customers.ts`) from a 2D
  scanner and fills name, birthday and address, warns under 21 or expired, and records `id_checked_at`. The license
  number is never kept. **QR code at the counter**: the shop turns on Sign-up form and prints the counter sign;
  customers fill `/join/<slug>` on their phone (21+ only, hidden bot field, 60 sign-ups an hour per shop, an existing
  phone / email is never changed or revealed, only a new "yes" to messages is taken). **Import** a CSV from Square,
  Clover or a spreadsheet (known phone / email updates that customer; up to 5,000 rows; groups made by name).
- **Permissions**: `customers.view / add / edit / delete`. Cashier gets view and add (look up and add at checkout);
  Manager gets view, add and edit (migration 0021 adds them to existing shops' roles). Export needs `customers.edit`.
- Visits, total spent and purchase history come with POS sales.

### Registers, cash drawers and time clock

Like Square / Clover / Lightspeed:

- **Every device is its own register** at one location, with its own cash drawer. Add it under Settings → Registers,
  then open `/activate` on the device and type the 8-letter activation code (works once, 24 hours). The device keeps a
  secret token in the httpOnly cookie `opalpos_register`; the web proxy sends it to the API as `X-Register-Token`.
- **People are not tied to a device.** Anyone switches in with their PIN on any register at a location they may work
  at (Users → Works at; empty = every location; the owner always everywhere).
- **The drawer belongs to the register**, shared by everyone on it: start with starting cash, pay in / pay out with a
  reason, end with the counted cash → expected and difference are saved. Cash sales and refunds join it with checkout.
- **Time clock** is separate: clock in / out on a register. Moving to another store mid-day = clock in there; the open
  shift at the first store ends at that moment. Managers fix times under Registers → Timecards (marked "Edited").
- **Permissions**: `registers.view / edit`, `drawer.use`, `timecards.view / edit`. Cashier gets `drawer.use`; Manager
  gets `registers.view`, `drawer.use` and both timecard permissions (migration 0022 adds them to existing shops' roles).

### Monitoring

*Admin → Monitoring* refreshes every 30 s and shows:

- **Checks:** database, Redis, background worker (from its 5-minute heartbeat), server disk, email and Sentry set-up.
- **API traffic:** requests, error rate, average and slowest-5% time for the last hour. Kept in memory, per API process.
- **Background jobs:** every Celery job records its last run in `job_runs`. Add new jobs to `JOBS` in
  `app/modules/monitoring/jobs.py` and run them through `run_recorded`.
- **Server errors:** any unhandled error answers `server_error` with an `id` and is saved in
  `error_events` with the shop it happened in. Errors are grouped by cause and deleted after 30 days.
- **Shop activity:** shops and staff active today / this week, and shops quiet for 14+ days.
