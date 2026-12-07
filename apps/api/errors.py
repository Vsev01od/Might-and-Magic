from django.core.exceptions import ValidationError as DomainError
from rest_framework import exceptions
from rest_framework.views import exception_handler


def api_error(exc, context):
    if isinstance(exc, DomainError):
        exc = exceptions.ValidationError(getattr(exc, "message_dict", None) or exc.messages)
    response = exception_handler(exc, context)
    if response is None:
        return None
    data = response.data
    detail = data.get("detail") if isinstance(data, dict) else None
    if detail is not None:
        response.data = {
            "code": getattr(detail, "code", "error"),
            "message": str(detail),
            "fields": {},
        }
    elif isinstance(data, dict):
        response.data = {
            "code": "validation_error",
            "message": "Проверьте значения полей.",
            "fields": data,
        }
    else:
        response.data = {
            "code": "validation_error",
            "message": " ".join(map(str, data)),
            "fields": {},
        }
    return response
