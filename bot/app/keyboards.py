from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

RETRY_CALLBACK_DATA = "retry_submit"


def retry_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔁 Повторить отправку",
                    callback_data=RETRY_CALLBACK_DATA,
                )
            ]
        ]
    )
