import pytest

from app.validators import (
    ValidationError,
    validate_company_name,
    validate_contact_name,
    validate_email,
    validate_raw_request,
)


def test_valid_values_normalized() -> None:
    assert validate_contact_name("  Ivan   Petrov ") == "Ivan Petrov"
    assert validate_email("  Ivan@Acme.IO ") == "ivan@acme.io"
    assert validate_company_name("  Acme   LLC ") == "Acme LLC"
    assert (
        validate_raw_request("  Нужна автоматизация заявок ")
        == "Нужна автоматизация заявок"
    )


@pytest.mark.parametrize("raw", ["", "I", "x" * 101])
def test_invalid_contact_name(raw: str) -> None:
    with pytest.raises(ValidationError):
        validate_contact_name(raw)


@pytest.mark.parametrize(
    "raw",
    ["", "plainaddress", "a@b", "a b@c.ru", "a@@b.ru"],
)
def test_invalid_email(raw: str) -> None:
    with pytest.raises(ValidationError):
        validate_email(raw)


def test_email_strips_surrounding_spaces() -> None:
    assert validate_email(" a@b.ru ") == "a@b.ru"


@pytest.mark.parametrize("raw", ["", "A", "x" * 201])
def test_invalid_company_name(raw: str) -> None:
    with pytest.raises(ValidationError):
        validate_company_name(raw)


@pytest.mark.parametrize("raw", ["", "short", "x" * 2001])
def test_invalid_raw_request(raw: str) -> None:
    with pytest.raises(ValidationError):
        validate_raw_request(raw)
