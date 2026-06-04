"""Shared constants. Slot definitions now live in core/slots.py; the per-slot dicts are
re-exported here for backwards compatibility (REQUIRED_SLOTS, SLOT_LABELS, SLOT_HINTS).
"""
from core.slots import (  # noqa: F401  (re-exported)
    CONFLICT_MEANINGFUL,
    REQUIRED_SLOTS,
    SLOT_HINTS,
    SLOT_LABELS,
)

# This string is the ONLY status a finished summary may carry. No code path sets "FINAL".
DRAFT_STATUS = "DRAFT — REQUIRES CLINICIAN REVIEW"

# HydraDB scoping
HYDRA_REFERENCE_SUBTENANT = "_reference"  # shared clinical-reference partition
