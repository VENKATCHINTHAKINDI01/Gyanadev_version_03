"""
api/rate_limit.py — Shared slowapi Limiter instance.

Split into its own module (rather than defined in api/main.py) so route
modules (auth/routes.py, api/routes/guru.py) can import it without a
circular import back into api.main, which builds the app from those routers.
"""
from __future__ import annotations
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
