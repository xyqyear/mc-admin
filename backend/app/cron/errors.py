from ..errors import INTERNAL_ERROR_MESSAGE, PublicOperationError


class CronError(ValueError):
    def __init__(self, message: str, *, public_message: str | None = None):
        super().__init__(message)
        self.public_message = public_message or message


class CronNotFound(CronError):
    pass


class CronConflict(CronError):
    pass


def cron_error_message(error: Exception) -> str:
    if isinstance(error, PublicOperationError):
        return str(error)
    if isinstance(error, CronError):
        return error.public_message
    return INTERNAL_ERROR_MESSAGE
