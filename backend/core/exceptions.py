"""Consistent error envelope:
{"error": {"code": "validation_error", "message": "...", "fields": {"field": ["msg"]}}}
"""
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler


def _flatten(detail):
    if isinstance(detail, dict):
        return {k: [str(x) for x in (v if isinstance(v, list) else [v])] for k, v in detail.items()}
    if isinstance(detail, list):
        return {"non_field_errors": [str(x) for x in detail]}
    return {}


def api_exception_handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        exc = exceptions.ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)
    if isinstance(exc, IntegrityError):
        exc = exceptions.ValidationError({"non_field_errors": ["This record conflicts with an existing one (duplicate)."]})
    response = exception_handler(exc, context)
    if response is None:
        return None
    code = "error"
    message = "Request failed."
    fields = {}
    if isinstance(exc, exceptions.ValidationError):
        code = "validation_error"
        fields = _flatten(exc.detail)
        first = next(iter(fields.values()), ["Invalid input."])
        message = first[0] if len(fields) == 1 else "Please correct the highlighted fields."
        if list(fields) in (["detail"], ["non_field_errors"]):
            message = first[0]
    elif isinstance(exc, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        code = "not_authenticated"
        message = str(getattr(exc, "detail", "Authentication required."))
    elif isinstance(exc, exceptions.PermissionDenied):
        code = "permission_denied"
        message = str(exc.detail)
    elif isinstance(exc, (exceptions.NotFound, Http404)):
        code = "not_found"
        message = "The requested record was not found or you do not have access to it."
    elif isinstance(exc, exceptions.Throttled):
        code = "throttled"
        message = str(exc.detail)
    else:
        detail = getattr(exc, "detail", None)
        message = str(detail) if detail else message
        if isinstance(detail, dict) and "detail" in detail:
            message = str(detail["detail"])
            code = str(getattr(detail["detail"], "code", code))
    response.data = {"error": {"code": code, "message": message, "fields": fields, "status": response.status_code}}
    return response
