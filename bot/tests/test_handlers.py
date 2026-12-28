from typing import cast

from aiogram.fsm.context import FSMContext

from app.handlers import (
    handle_cancel,
    handle_company_name,
    handle_contact_name,
    handle_email,
    handle_raw_request,
    handle_retry,
    handle_start,
)
from app.n8n_client import LeadPayload, N8nClient, WebhookDeliveryError
from app.states import LeadForm
from tests.conftest import (
    USER_ID,
    FakeCallbackQuery,
    FakeMessage,
    answer_texts,
    as_callback,
    as_message,
)


class FakeClient:
    def __init__(self, failures: int = 0) -> None:
        self.failures_left = failures
        self.payloads: list[LeadPayload] = []

    async def submit_lead(self, payload: LeadPayload) -> None:
        if self.failures_left > 0:
            self.failures_left -= 1
            raise WebhookDeliveryError("boom")
        self.payloads.append(payload)


async def test_full_dialog_sends_lead(fsm_state: FSMContext) -> None:
    client = FakeClient()
    start_msg = FakeMessage()
    await handle_start(as_message(start_msg), fsm_state)
    assert await fsm_state.get_state() == LeadForm.contact_name.state
    assert "Как вас зовут?" in answer_texts(start_msg)[-1]

    name_msg = FakeMessage("  Ivan  Petrov ")
    await handle_contact_name(as_message(name_msg), fsm_state)
    assert await fsm_state.get_state() == LeadForm.email.state
    assert answer_texts(name_msg) == ["Укажите рабочий email:"]

    email_msg = FakeMessage("IVAN@Acme.IO")
    await handle_email(as_message(email_msg), fsm_state)
    assert await fsm_state.get_state() == LeadForm.company_name.state

    company_msg = FakeMessage("Acme LLC")
    await handle_company_name(as_message(company_msg), fsm_state)
    assert await fsm_state.get_state() == LeadForm.raw_request.state

    request_msg = FakeMessage("Нужна автоматизация обработки B2B-заявок")
    await handle_raw_request(
        as_message(request_msg),
        fsm_state,
        cast(N8nClient, client),
    )

    assert await fsm_state.get_state() is None
    assert answer_texts(request_msg)[0] == "Отправляю заявку…"
    assert "Спасибо" in answer_texts(request_msg)[-1]
    assert client.payloads == [
        LeadPayload(
            contact_name="Ivan Petrov",
            email="ivan@acme.io",
            company_name="Acme LLC",
            raw_request="Нужна автоматизация обработки B2B-заявок",
            telegram_user_id=USER_ID,
        )
    ]


async def test_validation_error_keeps_step(fsm_state: FSMContext) -> None:
    await fsm_state.set_state(LeadForm.email)
    msg = FakeMessage("not-an-email")
    await handle_email(as_message(msg), fsm_state)

    assert await fsm_state.get_state() == LeadForm.email.state
    assert await fsm_state.get_data() == {}
    assert "Некорректный email" in answer_texts(msg)[0]
    assert "Укажите рабочий email:" in answer_texts(msg)[0]


async def test_failed_delivery_keeps_data_and_retry_works(
    fsm_state: FSMContext,
) -> None:
    client = FakeClient(failures=1)
    await fsm_state.set_state(LeadForm.raw_request)
    await fsm_state.update_data(
        contact_name="Ivan Petrov",
        email="ivan@acme.io",
        company_name="Acme LLC",
    )
    msg = FakeMessage("Нужна автоматизация обработки B2B-заявок")
    await handle_raw_request(as_message(msg), fsm_state, cast(N8nClient, client))

    assert await fsm_state.get_state() == LeadForm.submitting.state
    assert "Не получилось отправить" in answer_texts(msg)[-1]
    assert "reply_markup" in msg.answers[-1]

    retry_msg = FakeMessage()
    callback = FakeCallbackQuery(retry_msg, "retry_submit")
    await handle_retry(
        as_callback(callback),
        fsm_state,
        cast(N8nClient, client),
    )

    assert callback.answered == 1
    assert await fsm_state.get_state() is None
    assert "Спасибо" in answer_texts(retry_msg)[-1]
    assert len(client.payloads) == 1


async def test_cancel_clears_state(fsm_state: FSMContext) -> None:
    await fsm_state.set_state(LeadForm.company_name)
    msg = FakeMessage("/cancel")
    await handle_cancel(as_message(msg), fsm_state)
    assert await fsm_state.get_state() is None
    assert "/start" in answer_texts(msg)[0]


async def test_invalid_request_keeps_step(fsm_state: FSMContext) -> None:
    await fsm_state.set_state(LeadForm.raw_request)
    msg = FakeMessage("мало")
    await handle_raw_request(as_message(msg), fsm_state, cast(N8nClient, FakeClient()))
    assert await fsm_state.get_state() == LeadForm.raw_request.state
    assert "Опишите задачу" in answer_texts(msg)[0]
