import re
from typing import Any

import pytest
from mcp_common.testing import Caller

from app.server import SERVERS

KEY = "0123456789ab"
CARD = "8600 **** **** 4821"
bank, ucell = Caller(SERVERS["uzum-bank"]), Caller(SERVERS["ucell"])


async def test_tools_match_the_contract() -> None:
    await bank.check_contract(
        reading={"list_providers", "get_debt", "get_balance"},
        writing={"pay_bill", "transfer_p2p", "apply_installment", "change_card_limit"},
    )
    await ucell.check_contract(
        reading={"get_balance", "list_tariffs"}, writing={"top_up", "activate_package"}
    )


async def test_debt() -> None:
    providers = (await bank("list_providers", kind="electricity"))["items"]
    assert [p["name"] for p in providers] == ["Hududiy elektr tarmoqlari"]
    assert len((await bank("list_providers"))["items"]) > 5
    asked = {"provider_id": providers[0]["id"], "account": "1204821"}
    debt = await bank("get_debt", **asked)
    assert debt == await bank("get_debt", **asked)
    assert debt["provider"] == "Hududiy elektr tarmoqlari" and re.fullmatch(r"\d{4}-\d\d", debt["period"])
    amounts = [
        (await bank("get_debt", **{**asked, "account": str(n)}))["amount_uzs"] for n in range(10000, 10040)
    ]
    assert 0 in amounts
    assert all(a == 0 or (45_000 <= a <= 260_000 and a % 100 == 0) for a in amounts)


async def test_mistakes_are_explained() -> None:
    assert "Known: tashkent-electricity" in await bank.fails("get_debt", provider_id="x", account="12345")
    assert "account" in await bank.fails("get_debt", provider_id="comnet", account="my home")
    assert "kind" in await bank.fails("list_providers", kind="taxi")
    pay: dict[str, Any] = {"provider_id": "comnet", "account": "12345", "idempotency_key": KEY}
    assert "Not enough money" in await bank.fails("pay_bill", **pay, amount_uzs=9_000_000)
    assert "Known: 8600" in await bank.fails("pay_bill", **pay, amount_uzs=1, card="1111 **** **** 1111")
    for amount in (0, -5):
        assert "amount_uzs" in await bank.fails("pay_bill", **pay, amount_uzs=amount)
    assert "Not a number of Ucell" in await ucell.fails("get_balance", msisdn="+998 90 123 45 67")
    package = {"msisdn": "931234567", "package_id": "x", "idempotency_key": KEY}
    assert "Known: net-5" in await ucell.fails("activate_package", **package)


@pytest.mark.parametrize("number", ["+998 93 123-45-67", "998931234567", "93 123 45 67"])
async def test_phone_numbers(number: str) -> None:
    balance = await ucell("get_balance", msisdn=number)
    assert balance["msisdn"] == "+998931234567"
    assert balance == await ucell("get_balance", msisdn="931234567")


@pytest.mark.parametrize(
    ("call", "tool", "arguments", "id_name"),
    [
        (bank, "pay_bill", {"provider_id": "comnet", "account": "12345", "amount_uzs": 99_000}, "payment_id"),
        (bank, "transfer_p2p", {"recipient_masked_pan": CARD, "amount_uzs": 5_000}, "transfer_id"),
        (bank, "apply_installment", {"amount_uzs": 3_000_000, "months": 6}, "application_id"),
        (ucell, "top_up", {"msisdn": "931234567", "amount_uzs": 20_000}, "top_up_id"),
        (ucell, "activate_package", {"msisdn": "931234567", "package_id": "net-5"}, "activation_id"),
    ],
)
async def test_a_repeated_payment_is_the_same(
    call: Caller, tool: str, arguments: dict[str, Any], id_name: str
) -> None:
    first = await call(tool, **arguments, idempotency_key=KEY)
    assert first == await call(tool, **arguments, idempotency_key=KEY)
    assert first[id_name] != (await call(tool, **arguments, idempotency_key=KEY + "c"))[id_name]


async def test_card_limit() -> None:
    changed = await bank("change_card_limit", card=CARD, daily_limit_uzs=500_000, idempotency_key=KEY)
    assert changed == {"masked_pan": CARD, "status": "changed", "daily_limit_uzs": 500_000}
