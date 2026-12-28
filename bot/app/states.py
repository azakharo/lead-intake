from aiogram.fsm.state import State, StatesGroup


class LeadForm(StatesGroup):
    contact_name = State()
    email = State()
    company_name = State()
    raw_request = State()
    submitting = State()
