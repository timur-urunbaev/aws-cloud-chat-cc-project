# Mock MCP Tool Contracts

Transport: MCP Streamable HTTP, stateless. Every write/payment tool requires
`idempotency_key: string`. Amounts are integers in UZS. Default policy shown in brackets
(authoritative value lives in the registry).

## mcp-taxi
### yandex-go
`time` is `HH:MM` in Tashkent. Places are names: an unknown one is an error that lists the known ones.
- `estimate_fare(to, from?, time?, tariff?: "econom"|"comfort"|"business")` → `{from, to, tariff, price_uzs, eta_min, trip_min, distance_km}` [read]. Without `from`: the city centre
- `book_ride(from, to, time?, tariff, idempotency_key)` → `{ride_id, status, price_uzs, driver?}` [write]
- `ride_status(ride_id)` → `{status, eta_min, driver}` [read]
- `cancel_ride(ride_id, idempotency_key)` → `{status}` [write]
- `scooters_nearby(location)` → `{near, items[{id, distance_m, battery_percent, price_per_min_uzs}]}` [read]
- `transit_route(from, to)` → `{steps[{kind, line?, from, to, duration_min}], duration_min}` [read]

## mcp-food
### yandex-eda, uzum-tezkor (same tool set, different fixtures)
- `search_restaurants(dish?: str, district?: str, open_now?: bool)` → `{near, items[{id, name, rating, distance_km, eta_min, delivery_fee_uzs, open_now, hours, dishes[{id, name, price_uzs}]}], offered_instead[]}` [read]. The nearest first, at most 5. `dish` may also be a product or the name of a restaurant; `offered_instead` lists what there is when nothing was found
- `get_menu(restaurant_id)` → `{items[{id, name, price_uzs}]}` [read]
- `create_order(restaurant_id, items[{id, qty}], address, idempotency_key)` → `{order_id, total_uzs, eta_min}` [write]
- `order_status(order_id)` → `{status, eta_min}` [read]

## mcp-billing
### uzum-bank
- `list_providers(kind?: "electricity"|"gas"|"water"|"internet"|"mobile")` → `{items[{id, name}]}` [read]
- `get_debt(provider_id, account)` → `{amount_uzs, period}` [read]
- `get_balance()` → `{cards[{masked_pan, balance_uzs}]}` [read]
- `pay_bill(provider_id, account, amount_uzs, card?, idempotency_key)` → `{payment_id, status}` [payment, max 1 000 000 UZS]
- `transfer_p2p(recipient_masked_pan, amount_uzs, idempotency_key)` → `{transfer_id, status}` [payment, max 500 000 UZS]
- `apply_installment(amount_uzs, months, idempotency_key)`, `change_card_limit(card, daily_limit_uzs, idempotency_key)` [payment, disabled by default; exist to demonstrate permissions in 003]
### ucell
- `get_balance(msisdn)` → `{msisdn, tariff, balance_uzs, packages[]}` [read]
- `list_tariffs()` → `{items[], packages[]}` [read]
- `top_up(msisdn, amount_uzs, idempotency_key)` → `{status}` [payment, max 200 000 UZS]
- `activate_package(msisdn, package_id, idempotency_key)` → `{status}` [write]

## mcp-commerce (P3)
### yandex-lavka
- `search_products(query)` [read], `create_order(items, address, idempotency_key)` [write]
### yandex-dostavka
- `quote_delivery(from, to, size)` [read], `create_delivery(..., idempotency_key)` [write], `track(id)` [read]
### uzum-market
- `search_products(query, max_price_uzs?)` [read], `product_details(id)` (incl. installment info) [read], `create_order(product_id, qty, address, idempotency_key)` [write], `track_order(id)` [read]

Fixture rule: same input → same output (only `open_now` and `period` follow the clock); ids derived from `sha256(idempotency_key)`.
