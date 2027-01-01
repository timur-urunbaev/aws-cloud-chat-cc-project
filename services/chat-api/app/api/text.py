"""Text that users send."""

from pydantic import BeforeValidator


def _without_nul(value: object) -> object:
    return value.replace("\0", "") if isinstance(value, str) else value


# PostgreSQL cannot store this character.
WithoutNul = BeforeValidator(_without_nul)
