from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton


def main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="Status"),
                KeyboardButton(text="Auto Trade"),
            ],
            [
                KeyboardButton(text="Open Trades"),
                KeyboardButton(text="Close All"),
            ],
            [
                KeyboardButton(text="Analyze Now"),
                KeyboardButton(text="Settings"),
            ],
        ],
        resize_keyboard=True,
    )


def settings_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Symbol", callback_data="set_symbol"),
                InlineKeyboardButton(text="Timeframe", callback_data="set_tf"),
            ],
            [
                InlineKeyboardButton(text="Risk %", callback_data="set_risk"),
                InlineKeyboardButton(text="Max Positions", callback_data="set_maxpos"),
            ],
            [
                InlineKeyboardButton(text="Strategy", callback_data="set_strategy"),
                InlineKeyboardButton(text="Auto Trade", callback_data="toggle_auto"),
            ],
            [InlineKeyboardButton(text="Back", callback_data="back_main")],
        ]
    )
