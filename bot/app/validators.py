import re

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ValidationError(ValueError):
    """Ошибка ввода поля заявки с текстом для пользователя."""


def _clean_text(raw: str) -> str:
    return " ".join(raw.split())


def validate_contact_name(raw: str) -> str:
    value = _clean_text(raw)
    if not 2 <= len(value) <= 100:
        raise ValidationError("Имя должно быть от 2 до 100 символов.")
    return value


def validate_email(raw: str) -> str:
    value = raw.strip().lower()
    if len(value) > 254 or not _EMAIL_RE.match(value):
        raise ValidationError("Некорректный email. Пример: ivan@company.ru")
    return value


def validate_company_name(raw: str) -> str:
    value = _clean_text(raw)
    if not 2 <= len(value) <= 200:
        raise ValidationError("Название компании должно быть от 2 до 200 символов.")
    return value


def validate_raw_request(raw: str) -> str:
    value = raw.strip()
    if not 10 <= len(value) <= 2000:
        raise ValidationError("Опишите задачу текстом от 10 до 2000 символов.")
    return value
