"""Base class for errors the user can act on (spec §15).

Every subclass declares a stable ``code``, a suggested ``action`` and the HTTP ``status``
the API answers with, so no error reaches the user without a next step.
"""

from __future__ import annotations


class EcwError(Exception):
    code: str = "error"
    action: str = "Check the input and try again."
    status: int = 422
