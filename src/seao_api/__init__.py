"""seao_api: Python access to SEAO, Québec's public procurement system.

Unofficial: not affiliated with or endorsed by the Gouvernement du Québec.
Read the legal notice (docs/legal.md) before heavy use.

Quick tour::

    import seao_api as seao

    seao.log_to_console()                         # show progress messages

    # Live data, in memory (nothing written)
    df = seao.fetch_open_tenders(regions=[6], details=False)
    one = seao.fetch_avis("ef852c0d-e273-4d40-9119-68e1847e020a")

    # Same, saved as Parquet in ./seao_data (see seao.configure)
    seao.save_open_tenders(regions=[6, 13], categories=[43], suffix="mtl")

    # Open-data history (OCDS): build once, update weekly, then filter
    seao.build_or_update()
    rows = seao.read_opendata(["ocid", "date", "tender", "buyer"])
    hits = seao.filter_tenders(rows, title_contains="pompe", buyer_contains="laval")

    # Full SEAO detail of every notice matching a filter
    seao.save_filtered_avis(title_contains="véhicule", buyer_contains="montreal", suffix="mtl")
"""

from . import config, live
from ._http import RateLimiter
from ._utils import decode_json, log_to_console
from ._version import __version__
from .clients import SEAOAvisClient, SEAOFieldsClient, SEAOSearchClient, extract_uuid
from .config import configure, opendata_dir, opendata_path, output_dir, reset_configuration
from .detailed import avis_uuids, fetch_filtered_avis, save_filtered_avis
from .exceptions import (
    AvisNotFoundError,
    DatabaseNotFoundError,
    DataLocationWarning,
    NotFoundError,
    ResultLimitWarning,
    SEAOError,
    SEAOWarning,
)
from .filtering import SHORTCUTS, columns_needed, filter_tenders, get_path
from .live import fetch_avis, fetch_open_tenders, save_avis, save_open_tenders
from .opendata import build_or_update, read_opendata

__all__ = [
    "SHORTCUTS",
    "AvisNotFoundError",
    "DataLocationWarning",
    "DatabaseNotFoundError",
    "NotFoundError",
    "RateLimiter",
    "ResultLimitWarning",
    "SEAOAvisClient",
    "SEAOError",
    "SEAOFieldsClient",
    "SEAOSearchClient",
    "SEAOWarning",
    "__version__",
    "avis_uuids",
    "build_or_update",
    "columns_needed",
    "config",
    "configure",
    "decode_json",
    "extract_uuid",
    "fetch_avis",
    "fetch_filtered_avis",
    "fetch_open_tenders",
    "filter_tenders",
    "get_path",
    "live",
    "log_to_console",
    "opendata_dir",
    "opendata_path",
    "output_dir",
    "read_opendata",
    "reset_configuration",
    "save_avis",
    "save_filtered_avis",
    "save_open_tenders",
]

import logging as _logging

_logging.getLogger(__name__).addHandler(_logging.NullHandler())
