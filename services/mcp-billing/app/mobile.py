"""The tools of the mock Ucell: specs/002-mcp-services/contracts/mcp-tools.md."""

import re
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_common import READ, WRITE, Key, digest, fixture, make_id
from pydantic import BaseModel, Field

from app.common import Amount, pick

Msisdn = Annotated[
    str, Field(max_length=30, description="Phone number: +998 93 123 45 67. Ask the user, never invent it")
]
PackageId = Annotated[str, Field(max_length=64, description="`id` of a package from list_tariffs")]


class Tariff(BaseModel):
    id: str
    name: str
    price_uzs_month: int
    internet_gb: int
    minutes: int
    sms: int


class Package(BaseModel):
    id: str
    name: str
    price_uzs: int
    internet_gb: int
    days: int


class Tariffs(BaseModel):
    items: list[Tariff]
    packages: list[Package] = Field(description="Internet on top of a tariff")


class Rest(BaseModel):
    name: str
    left_gb: float
    days_left: int


class Balance(BaseModel):
    msisdn: str
    tariff: str
    balance_uzs: int
    packages: list[Rest]


class TopUp(BaseModel):
    top_up_id: str
    status: Literal["paid"]
    amount_uzs: int


class Activation(BaseModel):
    activation_id: str
    status: Literal["active"]
    package: str
    price_uzs: int


TARIFFS = [Tariff(**row) for row in fixture("ucell")["tariffs"]]
PACKAGES = {row["id"]: Package(**row) for row in fixture("ucell")["packages"]}

server = MCPServer("ucell", version="0.1.0")


def normalize(msisdn: str) -> str:
    digits = re.sub(r"\D", "", msisdn)
    found = re.fullmatch(r"(?:998)?((?:93|94|50)\d{7})", digits)
    if not found:
        raise ToolError("Not a number of Ucell. They look like +998 93 123 45 67, the code is 93, 94 or 50.")
    return f"+998{found[1]}"


@server.tool(annotations=READ)
def get_balance(msisdn: Msisdn) -> Balance:
    """Money, tariff and internet left on a Ucell number."""
    number = normalize(msisdn)
    seed = digest(number)
    package = list(PACKAGES.values())[seed % len(PACKAGES)]
    return Balance(
        msisdn=number,
        tariff=TARIFFS[seed % len(TARIFFS)].name,
        balance_uzs=seed % 600 * 100,
        packages=[
            Rest(
                name=package.name,
                left_gb=round(package.internet_gb * (10 + seed % 80) / 100, 1),
                days_left=1 + seed % package.days,
            )
        ],
    )


@server.tool(annotations=READ)
def list_tariffs() -> Tariffs:
    """Tariffs and internet packages of Ucell with prices in UZS."""
    return Tariffs(items=TARIFFS, packages=list(PACKAGES.values()))


@server.tool(annotations=WRITE)
def top_up(msisdn: Msisdn, amount_uzs: Amount, idempotency_key: Key) -> TopUp:
    """Put money on a Ucell number."""
    normalize(msisdn)
    return TopUp(top_up_id=make_id("topup", idempotency_key), status="paid", amount_uzs=amount_uzs)


@server.tool(annotations=WRITE)
def activate_package(msisdn: Msisdn, package_id: PackageId, idempotency_key: Key) -> Activation:
    """Add an internet package to a Ucell number."""
    normalize(msisdn)
    package = pick(PACKAGES, package_id, "package")
    return Activation(
        activation_id=make_id("activation", idempotency_key),
        status="active",
        package=package.name,
        price_uzs=package.price_uzs,
    )
