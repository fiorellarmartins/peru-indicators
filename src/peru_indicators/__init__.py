"""Comparable Peruvian indicators with traceable sources."""

from peru_indicators.catalog import describe, search
from peru_indicators.datasets import load_dataset

__version__ = "0.1.0.dev0"

__all__ = ["describe", "search", "load_dataset"]
