"""Faux telegram.error."""


class TelegramError(Exception):
    pass


class BadRequest(TelegramError):
    pass
