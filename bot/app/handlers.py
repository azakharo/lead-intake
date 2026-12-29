from typing import cast

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.keyboards import RETRY_CALLBACK_DATA, retry_keyboard
from app.n8n_client import LeadPayload, N8nClient, WebhookDeliveryError
from app.states import LeadForm
from app.validators import (
    ValidationError,
    validate_company_name,
    validate_contact_name,
    validate_email,
    validate_raw_request,
)

router = Router()

PROMPTS = {
    "contact_name": "Как вас зовут?",
    "email": "Укажите рабочий email:",
    "company_name": "Название компании:",
    "raw_request": (
        "Опишите задачу: какие документы нужно распознавать и в каком объёме "
        "в месяц (например, накладные, 400 документов в месяц)?"
    ),
}


@router.message(CommandStart())
async def handle_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(LeadForm.contact_name)
    await message.answer(
        "Здравствуйте! Оставьте заявку — мастер примет её за 4 коротких шага.\n"
        "Отменить диалог можно командой /cancel."
    )
    await message.answer(PROMPTS["contact_name"])


@router.message(Command("cancel"))
async def handle_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Диалог отменён. Чтобы начать заново, отправьте /start.")


@router.message(LeadForm.contact_name, F.text)
async def handle_contact_name(message: Message, state: FSMContext) -> None:
    try:
        value = validate_contact_name(message.text or "")
    except ValidationError as exc:
        await message.answer(f"{exc}\n\n{PROMPTS['contact_name']}")
        return
    await state.update_data(contact_name=value)
    await state.set_state(LeadForm.email)
    await message.answer(PROMPTS["email"])


@router.message(LeadForm.email, F.text)
async def handle_email(message: Message, state: FSMContext) -> None:
    try:
        value = validate_email(message.text or "")
    except ValidationError as exc:
        await message.answer(f"{exc}\n\n{PROMPTS['email']}")
        return
    await state.update_data(email=value)
    await state.set_state(LeadForm.company_name)
    await message.answer(PROMPTS["company_name"])


@router.message(LeadForm.company_name, F.text)
async def handle_company_name(message: Message, state: FSMContext) -> None:
    try:
        value = validate_company_name(message.text or "")
    except ValidationError as exc:
        await message.answer(f"{exc}\n\n{PROMPTS['company_name']}")
        return
    await state.update_data(company_name=value)
    await state.set_state(LeadForm.raw_request)
    await message.answer(PROMPTS["raw_request"])


async def _deliver(message: Message, state: FSMContext, n8n_client: N8nClient) -> None:
    if message.from_user is None:
        await message.answer("Не удалось определить пользователя Telegram.")
        return
    data = await state.get_data()
    payload = LeadPayload(
        contact_name=data["contact_name"],
        email=data["email"],
        company_name=data["company_name"],
        raw_request=data["raw_request"],
        telegram_user_id=message.from_user.id,
    )
    try:
        await n8n_client.submit_lead(payload)
    except WebhookDeliveryError:
        await message.answer(
            "Не получилось отправить заявку. Попробуйте ещё раз чуть позже.",
            reply_markup=retry_keyboard(),
        )
        return
    await state.clear()
    await message.answer(
        "Спасибо! Заявка получена. Мы свяжемся с вами в ближайшее время."
    )


@router.message(LeadForm.raw_request, F.text)
async def handle_raw_request(
    message: Message,
    state: FSMContext,
    n8n_client: N8nClient,
) -> None:
    try:
        value = validate_raw_request(message.text or "")
    except ValidationError as exc:
        await message.answer(f"{exc}\n\n{PROMPTS['raw_request']}")
        return
    await state.update_data(raw_request=value)
    await state.set_state(LeadForm.submitting)
    await message.answer("Отправляю заявку…")
    await _deliver(message, state, n8n_client)


@router.callback_query(LeadForm.submitting, F.data == RETRY_CALLBACK_DATA)
async def handle_retry(
    callback: CallbackQuery,
    state: FSMContext,
    n8n_client: N8nClient,
) -> None:
    await callback.answer()
    if callback.message is not None:
        await _deliver(cast(Message, callback.message), state, n8n_client)


@router.message()
async def handle_fallback(message: Message) -> None:
    await message.answer(
        "Пожалуйста, отправьте текстовое сообщение. /start — начать заново."
    )
