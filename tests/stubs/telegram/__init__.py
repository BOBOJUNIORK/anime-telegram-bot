"""Faux module telegram, limité à ce que les tests utilisent."""


class Update:
    def __init__(self, callback_query=None, message=None):
        self.callback_query = callback_query
        self.message = message

    @property
    def effective_message(self):
        return self.callback_query.message if self.callback_query else self.message


class CallbackQuery:
    def __init__(self, **fields):
        self.__dict__.update(fields)


class InlineKeyboardButton:
    def __init__(self, text, callback_data=None, url=None, **kwargs):
        self.text, self.callback_data, self.url = text, callback_data, url


class InlineKeyboardMarkup:
    def __init__(self, inline_keyboard):
        self.inline_keyboard = inline_keyboard
