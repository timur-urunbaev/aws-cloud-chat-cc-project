import pytest
from pydantic import ValidationError

from app.config import Settings


@pytest.mark.parametrize("environment", ["dev", "prod"])
def test_dev_tokens_work_only_locally(environment: str) -> None:
    with pytest.raises(ValidationError, match="AUTH_MODE=dev"):
        Settings(environment=environment, auth_mode="dev")


def test_cognito_needs_issuer_and_client() -> None:
    with pytest.raises(ValidationError, match="COGNITO_ISSUER"):
        Settings(environment="dev", auth_mode="cognito")


def test_password_is_not_printed() -> None:
    settings = Settings(db_password="hunter2")
    assert "hunter2" not in repr(settings) + str(settings.db_url)


def test_password_with_special_characters() -> None:
    assert Settings(db_password="a/b@c:d").db_url.password == "a/b@c:d"
