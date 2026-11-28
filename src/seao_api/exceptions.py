"""Exceptions and warnings raised by seao_api.

Network errors are not wrapped: they are raised as ``requests`` exceptions
(``requests.RequestException`` and its subclasses), so existing handling code
keeps working.
"""

from __future__ import annotations


class SEAOError(Exception):
    """Base class for the errors raised by seao_api."""


class NotFoundError(SEAOError, LookupError):
    """The SEAO API answered HTTP 404 for the requested resource."""


class AvisNotFoundError(NotFoundError):
    """The SEAO API answered HTTP 404 for a notice (avis) UUID or one of its sections."""


class DatabaseNotFoundError(SEAOError, FileNotFoundError):
    """The local open-data database does not exist yet (build it with ``build_or_update``)."""


class SEAOWarning(UserWarning):
    """Base class for the warnings emitted by seao_api."""


class DataLocationWarning(SEAOWarning):
    """A large file is about to be written to a location you did not choose explicitly,
    or the disk is short on free space."""


class ResultLimitWarning(SEAOWarning):
    """A SEAO search hit the server-side result cap (2,000 rows): the result is incomplete."""
