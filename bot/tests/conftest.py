from collections.abc import Sequence
from types import SimpleNamespace
from typing import cast

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, Message

USER_ID = 424242


class FakeMessage:
    def __init__(self, text: str | None = None, user_id: int = USER_ID) -> None:
        self.text = text
        self.from_user = SimpleNamespace(id=user_id)
        self.answers: list[dict[str, object]] = []

    async def answer(
        self,
        text: str,
        reply_markup: object | None = None,
        **kwargs: object,
    ) -> None:
        entry: dict[str, object] = {"text": text, **kwargs}
        if reply_markup is not None:
            entry["reply_markup"] = reply_markup
        self.answers.append(entry)


class FakeCallbackQuery:
    def __init__(self, message: FakeMessage, data: str) -> None:
        self.message = message
        self.data = data
        self.answered = 0

    async def answer(self, text: str | None = None, **kwargs: object) -> None:
        self.answered += 1


@pytest.fixture
def fsm_state() -> FSMContext:
    storage = MemoryStorage()
    key = StorageKey(bot_id=1, chat_id=USER_ID, user_id=USER_ID)
    return FSMContext(storage=storage, key=key)


def as_message(fake: FakeMessage) -> Message:
    return cast(Message, fake)


def as_callback(fake: FakeCallbackQuery) -> CallbackQuery:
    return cast(CallbackQuery, fake)


def answer_texts(fake: FakeMessage) -> Sequence[str]:
    return [str(item["text"]) for item in fake.answers]
