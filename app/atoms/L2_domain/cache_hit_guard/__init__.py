"""Cache-hit guard public API."""
from .atom import CacheHitGuard, record_cache_usage

__all__ = ['CacheHitGuard', 'record_cache_usage']
