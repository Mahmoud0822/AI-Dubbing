"""
API module for the AI Dubbing application.

This module contains all the API endpoints organized in a router.
"""

from .routes import router as api_router

__all__ = ["api_router"]
