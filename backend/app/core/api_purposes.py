"""What each API is for, in one line: the Swagger page shows it next to the address.

One line per API: METHOD /path | purpose. A new API needs its line here (tests/test_api_docs.py checks).
Rules and limits of an API belong in its own docstring; the page shows that when the API is opened.
"""

GROUPS = {
    "health": "For servers and monitoring, not for apps.",
    "auth": "Signing in to a shop: password, PIN, two-step login, and keeping the session alive.",
    "business": "The shop's own details and its locations (branches).",
    "stores": "Public pages of a shop's own web address.",
    "billing": "What the shop pays OpalPOS: its plan, invoices and promo code.",
    "saas admin": "For the OpalPOS team only (admin panel). Needs an admin token, not a shop token.",
    "status": "The public status page.",
    "notifications": "The bell: messages for one person.",
    "support": "Help tickets between a shop and OpalPOS.",
    "team": "The shop's people (managers, cashiers) and what each role may do.",
    "search": "The search box at the top of the app.",
    "shop settings": "How the shop works: receipts, payments, age check, taxes.",
    "catalog": "What the shop sells: products, their variants, and the lists they are sorted by.",
    "inventory": "How many of each item are in stock, and everything that changes it.",
    "product library": "Ready-made products a shop can copy instead of typing them in.",
    "purchasing": "Suppliers, the orders sent to them, what goes back to them and the credit they owe.",
    "customers": "The shop's customers, their groups and the sign-up form.",
    "registers": "Counters: setting up a device, its cash drawer, and the time clock.",
    "sales": "Selling at the register: price the cart, take the money, hold, return.",
    "offline": "What a register keeps on the device, to sell while the internet is down.",
    "offers": "Automatic discounts and deals.",
    "reports": "Sales and losses of the shop.",
    "card machines": "Card payments on the machine next to the register.",
    "add-ons": "Extra paid features a shop can turn on.",
    "reward points": "Points customers earn and use.",
    "dashboard": "The shop's home screen.",
    "platform": "Settings of OpalPOS itself: sign-ups, plans to choose from, feature flags.",
    "referrals": "Shops that bring other shops to OpalPOS.",
    "feedback": 'What\'s new notes and the "would you recommend us" question.',
    "privacy": "Customers asking to see or delete their personal data.",
    "staff": "Departments, jobs with pay rates, and moving people between locations.",
}

_LINES = """
GET /health | Check that the API and its database are running
POST /auth/register | Sign up a new shop with its owner
POST /auth/login | Log in with a username or email and a password
POST /auth/login/code | Finish the log-in with the two-step code
POST /auth/two-step/setup | Start turning on two-step login: get the QR code
POST /auth/two-step/enable | Turn two-step login on with the first code from the app
POST /auth/two-step/disable | Turn two-step login off for my account
POST /auth/two-step/recovery-codes | Get new recovery codes for a lost phone
POST /auth/refresh | Get a new access token before the old one ends, so the user stays logged in
POST /auth/logout | Log out: this session's refresh token stops working
POST /auth/password/forgot | Forgot password: email a reset code
POST /auth/password/reset | Forgot password: set a new one with the emailed code
POST /auth/password/set | New owner: set the first password from the invite email's link
POST /auth/pin | Switch to another staff member with their PIN on a device that is logged in
POST /auth/device-pin | Staff log in with their PIN on a register that was set up with its code
GET /auth/me | Who is logged in, with their role and permissions
GET /business | Read the shop's name, contact and other details
PATCH /business | Change the shop's details
GET /business/export | Download all the shop's data
GET /branches | List the shop's locations
POST /branches | Add a location
PATCH /branches/{branch_id} | Change a location, or turn it off
GET /stores/{slug} | Find a shop by its web address, for its log-in page
GET /subscription | See the shop's plan, trial days left and how much of the plan is used
GET /subscription/plans | List the plans the shop can be on
GET /subscription/invoices | List the bills OpalPOS sent to this shop
GET /subscription/discount | See the shop's promo code and credit
POST /subscription/discount | Use a promo code on the shop's plan
POST /admin/auth/login | Admin: log in with email and password
POST /admin/auth/password/forgot | Admin forgot password: email a reset code
POST /admin/auth/password/reset | Admin forgot password: set a new one with the code
POST /admin/auth/mfa | Admin: finish the log-in with the two-step code
GET /admin/auth/sessions | List the browsers where I am logged in to the admin panel
DELETE /admin/auth/sessions/{session_id} | Log out one of my other browsers
POST /admin/auth/logout | Admin: log out of this browser
POST /admin/auth/renew | Admin: get a new token while working, to stay logged in
POST /admin/auth/sessions/sign-out-others | Log out all my browsers except this one
GET /admin/auth/logins | See my own recent log-in tries
GET /admin/security/sessions | See where every admin is logged in
DELETE /admin/security/sessions/{session_id} | Log out any admin's browser
GET /admin/security/logins | See the log-in tries of all admins
GET /admin/security/allowed-ips | See which internet addresses may open the admin panel
PUT /admin/security/allowed-ips | Choose which internet addresses may open the admin panel
GET /admin/devices | See every shop's registers and which are online
POST /admin/devices/{register_id}/unlock | Open a shop's register locked by too many wrong PINs
POST /admin/devices/unlock-address | Let an internet address type activation codes again now
GET /admin/onboarding | See how far each new shop got with setting up
GET /admin/businesses/{business_id}/onboarding | See one shop's set-up steps, done and left
POST /admin/businesses/{business_id}/onboarding/remind | Remind an owner by email of the set-up steps left
GET /admin/search | Admin: search shops, people, invoices and tickets
GET /admin/shop-health | See which shops are doing badly and may leave
GET /admin/auth/me | Which admin is logged in
POST /admin/auth/password | Admin: change my own password
POST /admin/auth/2fa/setup | Admin: start turning on two-step login (QR code)
POST /admin/auth/2fa/enable | Admin: turn two-step login on with the first code
POST /admin/auth/2fa/disable | Admin: turn my two-step login off
POST /admin/auth/2fa/recovery-codes | Admin: get new recovery codes
GET /admin/admins | List the OpalPOS admins
POST /admin/admins | Add an OpalPOS admin
PATCH /admin/admins/{admin_id} | Change an admin, or turn their account off
POST /admin/admins/{admin_id}/reset-2fa | Turn off two-step login for an admin who lost their phone
GET /admin/stats | The totals at the top of the admin dashboard
GET /admin/dashboard-layout | Read how I arranged my admin dashboard
PUT /admin/dashboard-layout | Save how I arranged my admin dashboard
GET /admin/trends | The numbers behind the admin dashboard's charts
GET /admin/businesses | List and filter all shops
POST /admin/businesses | Register a new shop with its owner (OpalPOS does it for them)
GET /admin/businesses/{business_id}/setup | See a shop's stores and registers, and how far each store is
POST /admin/businesses/{business_id}/setup/stores | Set up a shop: add a store with its registers
POST /admin/businesses/{business_id}/setup/stores/{branch_id}/registers | Set up a shop: add more registers to a store
DELETE /admin/businesses/{business_id}/setup/registers/{register_id} | Set up a shop: remove a register
POST /admin/businesses/{business_id}/setup/registers/{register_id}/code | Make a new activation code for one register, for a shop on the phone
PUT /admin/businesses/{business_id}/setup/stores/{branch_id}/shipped | Mark a store's devices as shipped, or not shipped
POST /admin/businesses/{business_id}/setup/codes | Make the activation codes to print and send with the devices
GET /admin/businesses/{business_id} | Open one shop: owner, plan, usage and status
PATCH /admin/businesses/{business_id} | Change a shop's details, or suspend it
DELETE /admin/businesses/{business_id} | Delete a shop and all its data now, for good
POST /admin/businesses/{business_id}/approve | Approve a new shop so it can start
GET /admin/businesses/{business_id}/export | Download a shop's data as CSV files, to read
GET /admin/businesses/{business_id}/logins | See who tried to log in to a shop
GET /admin/backups/server | See if the nightly server backups are working
POST /admin/backups/restore/check | Check a shop's backup file before restoring it
POST /admin/backups/restore | Bring a shop back from its backup file
GET /admin/backups/all | Download a backup of all shops
GET /admin/businesses/{business_id}/backup | Download a backup of one shop, to restore later
POST /admin/businesses/{business_id}/deletion | Close a shop: delete it after some days
DELETE /admin/businesses/{business_id}/deletion | Stop a planned shop deletion
PATCH /admin/businesses/{business_id}/owner | Change the owner's name, contact or username
POST /admin/businesses/{business_id}/owner/password | Set a new password for a shop's owner
POST /admin/businesses/{business_id}/owner/two-step/reset | Turn off two-step login for an owner who lost their phone
POST /admin/businesses/{business_id}/sign-out | Log out everyone in a shop
POST /admin/businesses/{business_id}/open-as-owner | Open a shop as its owner, to help or test
GET /admin/businesses/{business_id}/test-data | See the test data admins left in a shop
DELETE /admin/businesses/{business_id}/test-data | Delete the test data admins left in a shop
GET /admin/businesses/{business_id}/activity | See what happened in a shop lately
GET /admin/plans | List the plans OpalPOS sells
POST /admin/plans | Add a plan
PATCH /admin/plans/{plan_id} | Change a plan's price or limits, or stop selling it
PATCH /admin/businesses/{business_id}/subscription | Change a shop's plan, trial or paying status
GET /admin/reports | OpalPOS income, lost shops and trials that became paying
GET /admin/reports/export | Download those reports as a CSV file
GET /admin/monitoring | See if the whole system is healthy right now
GET /admin/monitoring/errors | List the server errors
GET /admin/monitoring/errors/{fingerprint} | Open one server error with its details
POST /admin/monitoring/errors/{fingerprint}/fixed | Mark a server error as fixed
GET /admin/monitoring/alerts | See the warnings that are open and the ones solved
PUT /admin/monitoring/alerts/settings | Choose who gets the warnings
POST /admin/monitoring/alerts/test | Send a test warning
GET /status | Public: is OpalPOS working, now and in the last 90 days
GET /admin/emails | See the emails OpalPOS sent, and which failed
POST /admin/emails/test | Send a test email to check that email works
GET /admin/emails/templates | List the email texts admins can change
PUT /admin/emails/templates/{key} | Change the text of an email
DELETE /admin/emails/templates/{key} | Put an email back to its original text
POST /admin/emails/templates/{key}/preview | See how an email will look, without saving
POST /admin/emails/templates/{key}/test | Send this email text to myself to check it
GET /admin/emails/sms | See the text messages (SMS) sent, and if SMS is set up
POST /admin/emails/sms/test | Send a test SMS
GET /notifications | List my notifications
POST /notifications/read-all | Mark all my notifications as read
POST /notifications/{notification_id}/read | Mark one notification as read
GET /admin/notifications | Admin: list my notifications
POST /admin/notifications/read-all | Admin: mark all my notifications as read
POST /admin/notifications/{notification_id}/read | Admin: mark one notification as read
GET /admin/announcements | List the announcements sent to shops
POST /admin/announcements | Send an announcement to the shops
GET /support/tickets | List my shop's help tickets
POST /support/tickets | Ask OpalPOS for help: open a ticket
GET /support/tickets/{ticket_id} | Read one of my shop's tickets with its messages
POST /support/tickets/{ticket_id}/messages | Write a message in my shop's ticket
POST /support/tickets/{ticket_id}/close | Close my shop's ticket: the problem is solved
GET /admin/tickets | List the tickets of all shops
GET /admin/tickets/assignees | List the admins a ticket can be given to
GET /admin/tickets/replies | List the saved answers for tickets
POST /admin/tickets/replies | Save a new ready answer
PATCH /admin/tickets/replies/{reply_id} | Change a saved answer
DELETE /admin/tickets/replies/{reply_id} | Delete a saved answer
GET /admin/tickets/{ticket_id} | Admin: read a ticket with its messages and private notes
PATCH /admin/tickets/{ticket_id} | Change a ticket, such as its status or who handles it
POST /admin/tickets/{ticket_id}/messages | Answer a shop's ticket, or add a private note
GET /team/permissions | List everything a role can be allowed to do
GET /team/roles | List the roles, such as Manager and Cashier
POST /team/roles | Add a role with its permissions
PATCH /team/roles/{role_id} | Change a role's name or permissions
DELETE /team/roles/{role_id} | Delete a role
GET /team/users | List the shop's people
POST /team/users | Add a manager or cashier, with a password or a PIN
GET /team/admins | List the people a PIN-only user can be placed under
PATCH /team/users/{user_id} | Change a person's details, role, password or PIN
DELETE /team/users/{user_id} | Remove a person from the shop
POST /team/users/{user_id}/reset-two-step | Turn off two-step login for a person who lost their phone
GET /search | Search the whole shop from one box
GET /settings | Read all the shop's settings
PUT /settings/{section} | Save one part of the settings, such as receipts or payments
GET /taxes | List the shop's taxes
POST /taxes | Add a tax
PATCH /taxes/{tax_id} | Change a tax
DELETE /taxes/{tax_id} | Delete a tax
GET /categories | List the product categories
POST /categories | Add a category
PATCH /categories/{item_id} | Change a category
DELETE /categories/{item_id} | Delete a category
PUT /categories/order | Put the categories in the order the POS shows them
GET /labels | List the labels items can have, such as Clearance
POST /labels | Add a label
PATCH /labels/{item_id} | Change a label
DELETE /labels/{item_id} | Delete a label
GET /discounts | List the named discounts a cashier can pick
POST /discounts | Add a named discount
PATCH /discounts/{item_id} | Change a named discount
DELETE /discounts/{item_id} | Delete a named discount
GET /modifier-groups | List the modifier groups with their modifiers (extras added to an item)
POST /modifier-groups | Add a modifier group with its modifiers
PUT /modifier-groups/order | Put the modifier groups in the order they are asked for
GET /modifier-groups/{group_id} | Read one modifier group
PATCH /modifier-groups/{group_id} | Change a modifier group, or its whole list of modifiers
DELETE /modifier-groups/{group_id} | Delete a modifier group
PUT /modifier-groups/{group_id}/products | Put a modifier group on products, or take it off
POST /modifier-groups/{group_id}/modifiers | Add one modifier to a group
PATCH /modifier-groups/{group_id}/modifiers/{modifier_id} | Change one modifier, such as its price or availability
DELETE /modifier-groups/{group_id}/modifiers/{modifier_id} | Delete one modifier
GET /brands | List the brands
POST /brands | Add a brand
PATCH /brands/{item_id} | Change a brand
DELETE /brands/{item_id} | Delete a brand
GET /units | List the units, such as piece or box
POST /units | Add a unit
PATCH /units/{item_id} | Change a unit
DELETE /units/{item_id} | Delete a unit
GET /item-options | List the options items come in, such as flavor or strength
POST /item-options | Add an option with its choices
PATCH /item-options/{item_id} | Change an option
DELETE /item-options/{item_id} | Delete an option
GET /price-lists | List the selling price groups (other prices, such as wholesale or one store)
POST /price-lists | Add a selling price group
POST /price-lists/{item_id}/fill | Set many prices in a selling price group at once, e.g. 15% lower than normal
GET /price-lists/{item_id}/prices | See the prices in a selling price group next to the normal ones
PUT /price-lists/{item_id}/prices | Set the prices of some items in a selling price group
PATCH /price-lists/{item_id} | Change a selling price group
DELETE /price-lists/{item_id} | Delete a selling price group
GET /products | List and filter the shop's products
POST /products | Add a product
POST /products/bulk | Change, price or delete many products at once
GET /products/counts | Count the products that are low, sold out, or have no price or barcode
GET /products/sales | See how many of each product sold in the last 30 days
GET /products/export | Download the products as a CSV file
POST /products/import | Add or update many products from a CSV file
GET /products/{product_id} | Open one product with its variants
PUT /products/{product_id} | Change a product
DELETE /products/{product_id} | Delete a product
PUT /variants/{variant_id}/availability | Mark one variation sold out, or for sale again
GET /variants | Find an item to sell: scan a barcode or type its name
POST /variants/barcodes | Make barcodes for items that have none
GET /variants/prices | Get the prices of items at one location
GET /inventory | See how many of each item are in stock
GET /inventory/summary | Stock totals: items, value, low and out of stock
GET /inventory/slow | List items that stopped selling, with the money stuck in them
POST /inventory/adjust | Change the stock by hand: received, damaged, lost, counted
PUT /inventory/reorder | Set when an item is low and how many to order then
GET /inventory/history | See every stock change: what, when and by whom
GET /inventory/transfers | List the stock moves between locations
POST /inventory/transfers | Start moving stock to another location
GET /inventory/transfers/{transfer_id} | Open one stock move with its items
PATCH /inventory/transfers/{transfer_id} | Change a stock move that is not sent yet
POST /inventory/transfers/{transfer_id}/send | Send the stock: it leaves this location
POST /inventory/transfers/{transfer_id}/receive | Receive the stock at the other location
POST /inventory/transfers/{transfer_id}/cancel | Cancel a stock move
GET /inventory/counts | List the stock counts
POST /inventory/counts | Start counting the shelves
GET /inventory/counts/{count_id} | Open one stock count with its items
PUT /inventory/counts/{count_id}/lines | Save the numbers counted so far
POST /inventory/counts/{count_id}/scan | Count one item by its barcode: adds 1, or what a carton holds
POST /inventory/counts/{count_id}/finish | Finish the count: the stock becomes what was counted
POST /inventory/counts/{count_id}/cancel | Cancel a stock count: the stock stays as it was
GET /inventory/alerts | List items that are low, out of stock or expiring
GET /inventory/alert-settings | Read when the shop is warned about stock
PUT /inventory/alert-settings | Choose when the shop is warned about stock
GET /inventory/expiry | List batches by expiry date
PATCH /inventory/lots/{lot_id} | Correct a batch, such as its expiry date
POST /inventory/lots/{lot_id}/write-off | Take an expired batch off the stock
GET /library | Look through the ready-made products
GET /library/filters | Get the filter choices for the ready-made products
POST /library/add | Copy ready-made products into my shop
GET /admin/library | Admin: list the ready-made products
POST /admin/library | Admin: add a ready-made product
GET /admin/library/filters | Admin: get the filter choices for the ready-made products
POST /admin/library/import | Admin: add many ready-made products from a CSV file
POST /admin/library/delete | Admin: delete ready-made products
GET /admin/library/{product_id} | Admin: open one ready-made product
PUT /admin/library/{product_id} | Admin: change a ready-made product
GET /suppliers | List the suppliers
POST /suppliers | Add a supplier
PATCH /suppliers/{supplier_id} | Change a supplier
GET /purchase-orders | List the orders to suppliers
POST /purchase-orders | Write an order to a supplier
GET /purchase-orders/suggest | Get a suggestion of what to order: everything low
GET /purchase-orders/forecast | See what to order, from how fast each item sells
POST /purchase-orders/reorder | Write orders for everything low, one per supplier
GET /purchase-orders/{order_id} | Open one supplier order with its items
PATCH /purchase-orders/{order_id} | Change a supplier order
POST /purchase-orders/{order_id}/order | Mark the order as placed with the supplier
POST /purchase-orders/{order_id}/receive | The goods came: add them to the stock
POST /purchase-orders/{order_id}/close | Close a partly received order: the rest won't come
POST /purchase-orders/{order_id}/cancel | Cancel a supplier order
GET /supplier-returns | List what was sent back to suppliers
POST /supplier-returns | Send goods back to a supplier, or write it as a draft
GET /supplier-returns/{return_id} | Open one return to a supplier with its items
PATCH /supplier-returns/{return_id} | Change a return to a supplier
POST /supplier-returns/{return_id}/send | The goods leave: take them off the stock
POST /supplier-returns/{return_id}/credit | The supplier gave credit for a return: add it to what they owe
POST /supplier-returns/{return_id}/cancel | Cancel a return: goods that were sent are back in stock
GET /suppliers/{supplier_id}/credits | See what a supplier owes the shop, and how it came to that
POST /suppliers/{supplier_id}/credits | Use a supplier's credit, or note that they paid it out or gave more
DELETE /supplier-credits/{credit_id} | Delete a credit entry made by mistake
GET /customer-groups | List the customer groups
POST /customer-groups | Add a customer group
PATCH /customer-groups/{group_id} | Change a customer group
DELETE /customer-groups/{group_id} | Delete a customer group
GET /customers | List and search the customers
POST /customers | Add a customer
POST /customers/bulk | Delete many customers, or change their group, at once
GET /customers/export | Download the customers as a CSV file
POST /customers/import | Add or update many customers from a CSV file
GET /customers/signup-form | Read the settings of the customers' own sign-up page
PUT /customers/signup-form | Turn the customers' own sign-up page on or off
GET /customers/qr | Get the QR code customers scan to sign up
GET /customers/{customer_id} | Open one customer
PUT /customers/{customer_id} | Change a customer
DELETE /customers/{customer_id} | Delete a customer
GET /registers | List the shop's registers (counters)
POST /registers | Add a register and get its activation code
POST /registers/pair | Set this device up as a register while someone is logged in
POST /registers/activate | First step on a new device: set it up as a register with its activation code
GET /registers/device | Ask which shop and register this device belongs to
PATCH /registers/{register_id} | Rename a register, move it, or turn it off
DELETE /registers/{register_id} | Delete a register that was never used
POST /registers/{register_id}/code | Get a new activation code, for a new or changed device
POST /registers/{register_id}/unpair | Disconnect the device from this register (lost or stolen)
GET /registers/code-lock | See if this internet connection typed too many wrong activation codes
DELETE /registers/code-lock | Let this internet connection type activation codes again now
POST /registers/{register_id}/unlock-pins | Open a register locked by too many wrong PINs
GET /register | The register's start screen: is the drawer open, and what may this person do
POST /register/drawer/start | Start of the day: open the cash drawer with the starting cash
POST /register/drawer/move | Put cash in or take cash out of the drawer, with a reason
POST /register/drawer/open | Note that the drawer was opened without a sale
PUT /register/printer | Save which receipt printer this register uses
POST /register/drawer/count | Count the cash during the day, without ending the drawer
POST /register/drawer/end | End of the day: count the cash and close the drawer
POST /register/clock | Staff clock in or out of work
GET /drawers | List the past and open cash drawers
GET /drawers/{drawer_id} | Open one cash drawer: money in, out, expected and counted
POST /drawers/{drawer_id}/count | Add the cash count to a drawer that closed by itself
GET /timecards | See the hours people worked
PUT /timecards/{entry_id} | Correct someone's clock-in or clock-out time
DELETE /timecards/{entry_id} | Delete a wrong time entry
GET /register/offline | Offline: get the settings, taxes, offers, people and item list to keep on the device
POST /register/offline/items | Offline: get the new and changed items, with their prices here
POST /register/offline/sales | Offline: send the cash sales made while the internet was down
POST /register/quote | Work out the total of a cart with tax and discounts; nothing is saved
POST /register/sales | Finish the sale: take the payment and make the receipt
GET /register/quick-items | Get the one-tap items for the selling screen
GET /register/held | List the sales on hold
POST /register/held | Put a sale on hold to finish later
POST /register/held/{held_id}/resume | Continue a sale that was on hold
DELETE /register/held/{held_id} | Delete a sale on hold
POST /register/sales/{sale_id}/return | Take items back and return the money
GET /sales | List the past sales
GET /sales/{sale_id} | Open one sale with its items and payments
POST /sales/{sale_id}/email | Email the receipt to the customer
GET /offers | List the shop's offers
POST /offers | Add an offer
PATCH /offers/{offer_id} | Change an offer, or turn it on or off
DELETE /offers/{offer_id} | Delete an offer
GET /reports/sales | The sales report for the days you choose
GET /reports/losses | Stock that was damaged, stolen, lost or expired, and the money it cost
GET /card-terminals | List the shop's card machines
POST /card-terminals | Add a card machine
PUT /card-terminals/{terminal_id} | Change a card machine
DELETE /card-terminals/{terminal_id} | Remove a card machine
GET /register/terminal | Which card machine this register uses
POST /register/card-payments | Start a card payment on the card machine
GET /register/card-payments/{payment_id} | Check if the card payment was approved yet
POST /register/card-payments/{payment_id}/cancel | Stop a card payment before the customer pays
POST /register/card-payments/{payment_id}/void | Give back a card payment whose sale was not finished
GET /addons | List the add-ons and which ones my shop has
PUT /addons/{code} | Turn an add-on on or off for my shop
GET /admin/addons | Admin: list the add-ons
PATCH /admin/addons/{code} | Admin: change an add-on, such as its price
GET /admin/addons/shops/{business_id} | Admin: see one shop's add-ons
PUT /admin/addons/shops/{business_id}/{code} | Admin: turn an add-on on or off for a shop
GET /customers/{customer_id}/points | See a customer's reward points
POST /customers/{customer_id}/points | Add or take off a customer's points by hand
GET /dashboard | The numbers and charts of the shop's home screen
GET /dashboard/layout | Read how I arranged my home screen
PUT /dashboard/layout | Save how I arranged my home screen
GET /stores/{slug}/join | Public: what a shop's customer sign-up page shows
POST /stores/{slug}/join | Public: a customer signs up with a shop
GET /platform/status | Public: can new shops sign up, and is there maintenance
GET /platform/plans | Public: the plans to choose from when signing up
GET /features | Which new features are on for my shop
GET /admin/settings | Read the settings of OpalPOS itself
PATCH /admin/settings | Change sign-ups, the free trial or the maintenance notice
GET /admin/feature-flags | List the features that can be turned on per shop
POST /admin/feature-flags | Add a feature switch
PATCH /admin/feature-flags/{flag_id} | Choose which shops get a feature
DELETE /admin/feature-flags/{flag_id} | Delete a feature switch
GET /admin/audit-log | See what each admin did
GET /admin/billing | Totals of what shops owe and paid
GET /admin/billing/invoices | List the invoices of all shops
POST /admin/billing/invoices | Make an invoice for one shop
POST /admin/billing/invoices/run | Make this month's invoices for all paying shops
POST /admin/billing/invoices/{invoice_id}/void | Cancel an invoice made by mistake
GET /admin/billing/payments | List the payments from shops
POST /admin/billing/payments | Record that a shop paid
DELETE /admin/billing/payments/{payment_id} | Delete a payment recorded by mistake
POST /admin/billing/payments/{payment_id}/refunds | Give a shop its money back
GET /admin/billing/payments/{payment_id}/refunds | List the refunds of a payment
GET /admin/billing/coupons | List the promo codes
POST /admin/billing/coupons | Add a promo code
PATCH /admin/billing/coupons/{coupon_id} | Change a promo code, or turn it off
GET /admin/billing/shops/{business_id}/extras | See a shop's promo code and credit
POST /admin/billing/shops/{business_id}/discount | Give a shop a promo code
DELETE /admin/billing/shops/{business_id}/discount | Take a shop's promo code away
POST /admin/billing/shops/{business_id}/credit | Add or take away a shop's credit
GET /referrals | See my shop's invite link and the shops that used it
GET /admin/referrals | List which shops brought which shops
PUT /admin/referrals/settings | Change how the referral rewards work
POST /admin/referrals/{referral_id} | Give or refuse a referral reward
GET /whats-new | Read what is new in OpalPOS
POST /whats-new/seen | Mark the news as seen, so the dot goes away
GET /nps | Should this person be asked if they would recommend OpalPOS
POST /nps | Save the answer to "would you recommend OpalPOS"
GET /admin/changelog | Admin: list the "what's new" notes
POST /admin/changelog | Admin: write a "what's new" note
PUT /admin/changelog/{entry_id} | Admin: change a "what's new" note
DELETE /admin/changelog/{entry_id} | Admin: delete a "what's new" note
GET /admin/nps | Admin: see how many shops would recommend OpalPOS
PUT /admin/nps/settings | Admin: change how the recommend question is asked
GET /customers/{customer_id}/privacy-export | Give a customer a copy of their personal data
POST /customers/{customer_id}/privacy-delete | Delete a customer's personal data because they asked
GET /privacy-requests | List the privacy requests the shop handled
GET /admin/privacy | Admin: see the privacy requests and how long data is kept
POST /admin/privacy/requests | Admin: write down a privacy request that came to OpalPOS
POST /admin/privacy/requests/{request_id} | Admin: close a privacy request
PUT /admin/privacy/retention | Admin: choose how long old data is kept
GET /departments | List the departments
POST /departments | Add a department to a location
PATCH /departments/{department_id} | Change a department
DELETE /departments/{department_id} | Delete a department
POST /team/users/{user_id}/transfer | Move a person to another location or department
GET /team/transfers | List the moves of people, done and planned
POST /team/transfers/{move_id}/cancel | Cancel a planned move of a person
GET /jobs | List the jobs people clock in for, such as Cashier
POST /jobs | Add a job
PATCH /jobs/{job_id} | Change a job
DELETE /jobs/{job_id} | Delete a job nobody worked in
PUT /team/users/{user_id}/jobs | Choose which jobs a person does
"""

PURPOSES: dict[str, str] = dict(line.split(" | ", 1) for line in _LINES.strip().splitlines())


def purpose_of(method: str, path: str) -> str | None:
    return PURPOSES.get(f"{method.upper()} {path.removeprefix('/api/v1')}")
