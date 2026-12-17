"""Faux module telegram.ext."""


class CommandHandler:
    def __init__(self, command, callback):
        self.command, self.callback = command, callback


class MessageHandler:
    def __init__(self, filters, callback):
        self.callback = callback


class CallbackQueryHandler:
    def __init__(self, callback, pattern=None):
        self.callback, self.pattern = callback, pattern


class _Filter:
    def __and__(self, other):
        return self

    def __invert__(self):
        return self


class filters:
    TEXT = _Filter()
    COMMAND = _Filter()


class ContextTypes:
    DEFAULT_TYPE = object


class Application:
    pass
