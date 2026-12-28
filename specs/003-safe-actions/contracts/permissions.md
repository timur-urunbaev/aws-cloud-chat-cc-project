# Permissions & Confirmation Contract

## Action keys and defaults

| Service | Action key | Tools | Default | Default max (UZS) |
|---|---|---|---|---|
| yandex-go | `book_ride` | book_ride, cancel_ride | on (confirm) | 300 000 |
| yandex-eda | `place_order` | create_order | on (confirm) | 500 000 |
| uzum-tezkor | `place_order` | create_order | on (confirm) | 500 000 |
| yandex-lavka | `place_order` | create_order | on (confirm) | 500 000 |
| yandex-dostavka | `create_delivery` | create_delivery | on (confirm) | 200 000 |
| uzum-market | `place_order` | create_order | on (confirm) | 2 000 000 |
| uzum-market | `installment` | create_order with installment=true | **off** | — |
| uzum-bank | `pay_bills` | pay_bill | on (confirm) | 1 000 000 |
| uzum-bank | `p2p_transfer` | transfer_p2p | **off** | 500 000 |
| uzum-bank | `installment_credit` | apply_installment | **off** | — |
| uzum-bank | `change_card_limits` | change_card_limit | **off** | — |
| ucell | `top_up` | top_up | on (confirm) | 200 000 |
| ucell | `change_tariff` | activate_package | on (confirm) | — |

Read tools are always allowed while the service is enabled. Global daily payment limit: 2 000 000 UZS per user.

## JSON shape (`user_service_settings.permissions`)

```json
{"pay_bills": {"allowed": true, "max_amount_uzs": 1000000},
 "p2p_transfer": {"allowed": false},
 "installment_credit": {"allowed": false},
 "change_card_limits": {"allowed": false}}
```

## Endpoints (chat-api)

- `POST /api/tool-calls/{tool_call_id}/confirm` → `200 {status: "executed", result_summary}` or SSE continuation; `404` if not owner/expired; `409` if already decided; `422` on args hash mismatch.
- `POST /api/tool-calls/{tool_call_id}/reject` → `200 {status: "rejected"}`.
- `GET /api/tool-calls?status=pending_confirmation` → pending cards for reload.

## `confirmation_required` SSE payload

```json
{"tool_call_id": "…", "service": "uzum-bank", "action": "pay_bills",
 "title": {"uz": "Elektr uchun to'lov", "ru": "Оплата электроэнергии", "en": "Electricity bill"},
 "fields": [{"label": "Provider", "value": "Hududiy elektr tarmoqlari"},
            {"label": "Account", "value": "•••• 4821"}],
 "amount": 85000, "currency": "UZS", "expires_at": "2026-12-20T14:05:00Z"}
```

## Block reasons (returned to the model and audit)

`service_disabled`, `action_not_allowed`, `amount_over_tool_limit`, `amount_over_user_limit`,
`daily_limit_reached`, `rate_limited`, `schema_invalid`, `confirmation_expired`, `args_mismatch`.
