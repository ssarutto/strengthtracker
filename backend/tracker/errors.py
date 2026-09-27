from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler as drf_handler

class Conflict(APIException):
    status_code = 409
    default_detail = "The data changed. Reload and review before retrying."

def exception_handler(exc, context):
    from django.db import IntegrityError
    from django.core.exceptions import ValidationError as DjangoValidationError
    if isinstance(exc, DjangoValidationError):
        from rest_framework.exceptions import ValidationError
        exc = ValidationError({"detail": exc.messages})
    if isinstance(exc, IntegrityError):
        exc = Conflict("A uniqueness or data-integrity conflict prevented this write. Reload before retrying.")
    if isinstance(exc, ValueError):
        from rest_framework.exceptions import ValidationError
        exc = ValidationError({"detail": str(exc)})
    return drf_handler(exc, context)
