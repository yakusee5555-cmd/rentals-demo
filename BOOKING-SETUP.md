# Online booking, WhatsApp and AutoRental launch guide

This package extends the local SEO edition to 88 routes. It uses the existing static generator plus a Python WSGI application and SQLite database. All 27 location drafts are retained. No real merchant account, production domain, fleet, or business listing has been verified; booking and indexing are disabled by default. Never treat the sample catalogue as actual stock.

## Preview

Python 3.10+ is required; no dependencies are needed for the local preview.

```sh
python source/build.py
python backend/server.py
```

Open http://127.0.0.1:8000/reserve/ in your browser. Opening `site/index.html` directly previews the design only; API calls require the server.

## WhatsApp

Confirm that the existing number in `source/business.json` is the client's actual business WhatsApp number and that the phone number is correct. Set `contact_verified` to true only after verification. Store WhatsApp as digits with country code, no plus or spaces. Rebuild. The manual inquiry form sends prefilled vehicle, dates, pickup/return location and notes through click-to-chat, with the customer pressing Send. The mobile navigation includes a WhatsApp button; online booking status has a reference-only support link. No automated WhatsApp messages are sent; automatic notifications would require an approved WhatsApp Business API account and templates.

## AutoRental schema and SEO

Fill in the verified HTTPS domain, address, actual business phone, maps listing, hours, postal code and optional official image URL/coordinates/social links. Add `opening_hours_specification` objects with schema.org dayOfWeek, opens and closes that agree with the visible `hours` text. Approve genuine service areas and public routes; set production true only after verification. Run `python source/build.py`. Approved pages receive a single stable `AutoRental` entity, WebSite publisher relationship, verified areas served, applicable service entities and breadcrumbs. Draft pages remain noindex; no review/rating markup or invented physical branches. `/reserve/` and `/book/` remain noindex. Submit `/sitemap.xml` via Search Console after deploying; validate homepage/contact/location pages in Google's Rich Results Test and Schema Markup Validator. See LOCAL-SEO.md for location approval workflow. Schema cannot guarantee rankings.

## Razorpay test mode

Use a merchant's authorized test account. Enable automatic payment capture in Razorpay, and configure a webhook for `payment.captured` at `https://YOUR-TEST-HOST/api/webhook` using a separately generated webhook secret. The test host must be reachable over HTTPS for callbacks; protect other staging routes as appropriate. Do not use real card details in test mode. Supply secrets in environment variables (not public HTML or Git). Example commands for Bash:

```sh
export BOOKING_MODE=test
export RAZORPAY_KEY_ID=rzp_test_REPLACE
export RAZORPAY_KEY_SECRET=REPLACE
export RAZORPAY_WEBHOOK_SECRET=REPLACE
# Explicitly seed a fictional test unit; amounts are integer paise.
python backend/admin.py add-unit TEST-001 swift 150000 500000
python backend/server.py
```

This sample creates a test Swift for ₹1,500/24h, ₹5,000 deposit. No sample unit is automatically created. Windows PowerShell uses `$env:BOOKING_MODE='test'` etc. Local test/production DBs are separate by default. If using BOOKING_DB, use different absolute paths per environment. Test a successful capture, failure, abandonment, repeat verification, webhook retry and an expired hold before going live. The automated tests mock the payment API; they do not prove real merchant integration.

## Live operation

- Complete `business.json`, approve real catalogue models and location pages, populate `booking_areas` with approved locations suitable for same-area return, provide all rental policies, set `booking_enabled` and `production` true, then rebuild. Confirm legal rental eligibility, vehicle permits and insurance, tax, cancellation/deposit/refund and privacy policies with the client. Live rates must be actual all-inclusive upfront daily rates for same-area pickup; no online fee calculation for delivery extras, dynamic dates, hourly/monthly, driver-assisted or different return locations. Direct those trips to manual quotes.
- Obtain the client's verified Razorpay live merchant account, enable capture and configured payment methods (UPI/cards/net banking if enabled), set `BOOKING_MODE=live`, supply live key ID, secret and webhook secret via server secret manager. Never share credentials in chat. Configure signed webhook as above on production HTTPS domain.
- Add actual physical fleet units with unique internal IDs and approved catalogue model IDs via `python backend/admin.py add-unit UNIT_ID MODEL_ID RATE_PAISE DEPOSIT_PAISE`. Use real confirmed prices, not sample rates. `list-units` and `list-bookings` show inventory and reservation references. For off-platform bookings/maintenance use `block UNIT_ID YYYY-MM-DDTHH:MM YYYY-MM-DDTHH:MM REASON` (IST), `list-blocks`, `unblock ID`. Never double-enter bookings. `disable-unit UNIT_ID` prevents new booking on a unit; existing bookings still require attention. `reconcile ORDER_ID PAYMENT_ID` queries Razorpay and reconciles captured payments. All commands run on the host through authorized SSH, not a public admin UI.
- Deploy to a single host with persistent, access-restricted SQLite storage (not ephemeral static hosting). Install a production WSGI server, e.g. `pip install gunicorn`, and launch `gunicorn --chdir backend --bind 127.0.0.1:8000 --workers 2 --threads 4 server:application` behind a TLS reverse proxy. Rate-limit public availability and reservation endpoints at the proxy, limit request sizes, monitor failed API requests and signed webhooks, and protect logs/backups. Never publish source or private storage through a web server. Use separate test and production deployments. Restrict access to customer data, define retention/deletion, backups and privacy policy. Keep keys available for reconciling outstanding payments; don't disable the service until outstanding orders are settled.
- A hold lasts 15 minutes. Price and stock are recalculated in a transaction; concurrent overlapping holds cannot allocate one vehicle twice. The browser never sets the amount charged. Confirm only after HMAC checks and Razorpay's captured status, order ID, currency and amount match; webhook retries are idempotent. Late captures become `paid_review`, not confirmed bookings. Staff must reconcile, contact the renter and refund or arrange an alternative using the merchant dashboard. Cancellation, deposit refunds, invoice generation, identity verification, automatic messages and a customer/admin dashboard are not implemented. Staff must monitor paid_review and reconciliation cases; do not launch without an operational process. Status lookup is via secret token stored in that browser's session; save the reference for manual support. A formal security review, merchant end-to-end checkout test and live monitoring remain required.

## Automated checks

```sh
cd backend
python test_booking.py
```

Seven tests passed locally: server amount validation and overlap, signature and capture checks, late payment, idempotent webhook and private status token, concurrent reservation, manual availability block, disabled configuration and private-path protection. Provider is mocked; real transactions were not attempted.

## Official references
- https://schema.org/AutoRental
- https://developers.google.com/search/docs/appearance/structured-data/local-business
- https://faq.whatsapp.com/5913398998672934/
- https://razorpay.com/docs/payments/payment-gateway/web-integration/standard/integration-steps/
- https://razorpay.com/docs/webhooks/validate-test/
