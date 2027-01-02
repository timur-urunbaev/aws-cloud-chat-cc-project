import json

import pytest

from api_common.metrics import emit
from api_common.models import uuid7


async def test_metric_format(capsys: pytest.CaptureFixture[str]) -> None:
    await emit({"CostUSD": (0.5, "None")}, {}, {"provider": "mock"})
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    directive = record["_aws"]["CloudWatchMetrics"][0]
    assert directive["Namespace"] == "Xop"
    assert directive["Dimensions"] == [["environment"], ["environment", "provider"]]
    assert (record["CostUSD"], record["environment"], record["provider"]) == (0.5, "local", "mock")


def test_uuid7_is_valid_and_sortable() -> None:
    ids = [uuid7() for _ in range(3)]
    assert all(i.version == 7 and i.variant == "specified in RFC 4122" for i in ids)
    assert ids[0].int >> 80 <= ids[-1].int >> 80
