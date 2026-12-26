"""Coletor e conversor Lake Hive dos dados abertos da ANS (saúde suplementar)."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("ans-fetcher")
except PackageNotFoundError:
    __version__ = "0.0.0"

__all__ = ["__version__"]
