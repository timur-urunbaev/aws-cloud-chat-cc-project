"""The tools of the mock Uzum Bank: specs/002-mcp-services/contracts/mcp-tools.md."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_common import READ, WRITE, Key, digest, fixture, make_id
from pydantic import BaseModel, Field

from app.common import Amount, pick

type Kind = Literal["electricity", "gas", "water", "internet", "mobile"]

Account = Annotated[
    str, Field(pattern=r"^\d{5,14}$", description="Number of the account or the phone, digits only")
]
ProviderId = Annotated[str, Field(max_length=64, description="`id` from list_providers")]
MaskedCard = Annotated[str, Field(pattern=r"^\d{4} \*{4} \*{4} \d{4}$", description="8600 **** **** 1234")]


class Provider(BaseModel):
    id: str
    name: str
    kind: Kind


class Providers(BaseModel):
    items: list[Provider]


class Debt(BaseModel):
    provider: str
    account: str
    amount_uzs: int = Field(description="0 if everything is paid")
    period: str = Field(description="The month it is for")


class Card(BaseModel):
    masked_pan: str
    balance_uzs: int


class Cards(BaseModel):
    cards: list[Card]


class Payment(BaseModel):
    payment_id: str
    status: Literal["paid"]
    amount_uzs: int


class Transfer(BaseModel):
    transfer_id: str
    status: Literal["sent"]
    amount_uzs: int


class Application(BaseModel):
    application_id: str
    status: Literal["under_review"]


class CardLimit(BaseModel):
    masked_pan: str
    status: Literal["changed"]
    daily_limit_uzs: int


class Row(Provider):
    debt_from_uzs: int
    debt_to_uzs: int


PROVIDERS = {row["id"]: Row(**row) for row in fixture("billing")["providers"]}
# The same for everyone: there are no customers here.
CARDS = {
    card.masked_pan: card
    for card in (
        Card(masked_pan="8600 **** **** 4821", balance_uzs=2_450_000),
        Card(masked_pan="9860 **** **** 1307", balance_uzs=380_000),
    )
}
PAID_ONE_OF = 5

server = MCPServer("uzum-bank", version="0.1.0")


def last_month() -> str:
    today = datetime.now(UTC) + timedelta(hours=5)
    return f"{today.replace(day=1) - timedelta(days=1):%Y-%m}"


def card_with(amount: int, masked_pan: str | None) -> Card:
    card = pick(CARDS, masked_pan or next(iter(CARDS)), "card")
    if card.balance_uzs < amount:
        raise ToolError(f"Not enough money on {card.masked_pan}: {card.balance_uzs} UZS.")
    return card


@server.tool(annotations=READ)
def list_providers(kind: Kind | None = None) -> Providers:
    """Companies whose bills can be paid with Uzum Bank."""
    rows = [row for row in PROVIDERS.values() if kind in (None, row.kind)]
    return Providers(items=[Provider(id=row.id, name=row.name, kind=row.kind) for row in rows])


@server.tool(annotations=READ)
def get_debt(provider_id: ProviderId, account: Account) -> Debt:
    """How much is to be paid to a provider. Ask the user for the number of the account, never invent it."""
    provider = pick(PROVIDERS, provider_id, "provider")
    seed = digest(provider_id, account)
    amount = provider.debt_from_uzs + seed % (provider.debt_to_uzs - provider.debt_from_uzs)
    return Debt(
        provider=provider.name,
        account=account,
        amount_uzs=0 if seed % PAID_ONE_OF == 0 else round(amount / 100) * 100,
        period=last_month(),
    )


@server.tool(annotations=READ)
def get_balance() -> Cards:
    """Cards of the user and the money on them."""
    return Cards(cards=list(CARDS.values()))


@server.tool(annotations=WRITE)
def pay_bill(
    provider_id: ProviderId,
    account: Account,
    amount_uzs: Amount,
    idempotency_key: Key,
    card: MaskedCard | None = None,
) -> Payment:
    """Pay a bill from a card of the user, the first one unless another is named."""
    pick(PROVIDERS, provider_id, "provider")
    card_with(amount_uzs, card)
    return Payment(payment_id=make_id("payment", idempotency_key), status="paid", amount_uzs=amount_uzs)


@server.tool(annotations=WRITE)
def transfer_p2p(recipient_masked_pan: MaskedCard, amount_uzs: Amount, idempotency_key: Key) -> Transfer:
    """Send money to the card of another person."""
    card_with(amount_uzs, None)
    return Transfer(transfer_id=make_id("transfer", idempotency_key), status="sent", amount_uzs=amount_uzs)


@server.tool(annotations=WRITE)
def apply_installment(amount_uzs: Amount, months: Literal[3, 6, 12], idempotency_key: Key) -> Application:
    """Apply for an instalment plan."""
    return Application(application_id=make_id("application", idempotency_key), status="under_review")


@server.tool(annotations=WRITE)
def change_card_limit(card: MaskedCard, daily_limit_uzs: Amount, idempotency_key: Key) -> CardLimit:
    """Change how much can be spent with a card in a day."""
    found = pick(CARDS, card, "card")
    return CardLimit(masked_pan=found.masked_pan, status="changed", daily_limit_uzs=daily_limit_uzs)
