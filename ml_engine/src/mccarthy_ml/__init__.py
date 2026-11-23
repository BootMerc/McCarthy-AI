"""McCarthy AI ML engine.

Pure Python. Nothing in this package may import the web stack (FastAPI, SQLAlchemy,
Celery, Redis): the backend depends on this package, never the reverse (ADR-0013).
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("mccarthy-ml")
except PackageNotFoundError:  # running from a source checkout that is not installed
    __version__ = "0+unknown"

__all__ = ["__version__"]
