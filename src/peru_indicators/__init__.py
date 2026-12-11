"""Comparable Peruvian indicators with traceable sources."""

from peru_indicators.catalog import describe, search
from peru_indicators.datasets import load_dataset
from peru_indicators.downloads import download_dataset, list_datasets

__version__ = "0.4.0"

__all__ = ["describe", "search", "load_dataset", "list_datasets", "download_dataset"]
