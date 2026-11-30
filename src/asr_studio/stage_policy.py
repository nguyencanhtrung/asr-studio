"""Strict, durable stage-policy contract shared by the operator and extension APIs.

The policy format is deliberately independent from admission.  A client may
understand a format while the server keeps that format fenced from execution
until the runtime cutover is complete.
"""

from __future__ import annotations

import json
import math
from typing import Any

STAGE_POLICY_CONTRACT_VERSION = 1
STAGE_POLICY_FORMAT_VERSION = 1
LEGACY_STAGE_POLICY_FORMAT = 0
STAGE_POLICY_FORMATS = frozenset({STAGE_POLICY_FORMAT_VERSION})
KNOWN_WORKFLOW_POLICY_FORMATS = frozenset({LEGACY_STAGE_POLICY_FORMAT, STAGE_POLICY_FORMAT_VERSION})
# ``draining`` was never a safe persisted runtime mode: it could be mistaken for
# an admission state while workers were still claiming work.  Drain is represented
# by the active-task/slot status reported by the operator command instead.
STAGE_ADMISSION_STATES = frozenset({"enabled", "disabled"})
STAGE_POLICY_KEYS = frozenset({"asr", "diarization", "notes"})


class StagePolicyValidationError(ValueError):
    """A client-visible stage-policy validation failure."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def persisted_format_version(value: object) -> int | None:
    """Decode a stored marker without SQLite/Python numeric coercion.

    SQLite columns declared ``INTEGER`` still accept REAL, TEXT, and BLOB values
    when their checks permit them.  Only an actual Python ``int`` representing a
    known format is executable; all other values remain quarantined.
    """
    if type(value) is int and value in KNOWN_WORKFLOW_POLICY_FORMATS:
        return value
    return None


def persisted_format_for_response(value: object) -> object:
    """Keep an unknown stored marker visible while guaranteeing JSON safety."""
    if isinstance(value, float) and not math.isfinite(value):
        return "Infinity" if value > 0 else "-Infinity" if value < 0 else "NaN"
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"blob:{bytes(value).hex()}"
    if value is None or isinstance(value, (str, int, float)):
        return value
    return str(value)


def validate_format_version(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise StagePolicyValidationError(
            "invalid_stage_policy_format", "format_version must be an integer."
        )
    if value not in STAGE_POLICY_FORMATS:
        raise StagePolicyValidationError(
            "unsupported_stage_policy_format",
            "The requested stage-policy format is not supported.",
        )
    return value


def validate_policy_values(
    *, format_version: object, asr: object, diarization: object, notes: object
) -> dict[str, object]:
    version = validate_format_version(format_version)
    values = {"asr": asr, "diarization": diarization, "notes": notes}
    if any(type(value) is not bool for value in values.values()):
        raise StagePolicyValidationError(
            "invalid_stage_policy", "Stage policy values must be booleans."
        )
    return {"format_version": version, **values}


def validate_intent(value: object) -> int:
    """Validate the only durable create-time intent a capable client pins."""
    if not isinstance(value, dict) or set(value) != {"format_version"}:
        raise StagePolicyValidationError(
            "invalid_stage_policy_intent",
            "stage_policy intent must contain only format_version.",
        )
    return validate_format_version(value["format_version"])


def decode_persisted_intent(value: object) -> dict[str, object] | None:
    """Decode and strictly validate an intent stored in an extension row.

    Persisted JSON is untrusted recovery data.  In particular, ``json.loads``
    can raise ``RecursionError`` before the shape validator gets a chance to
    reject an excessively nested value.  Callers use ``None`` as the durable
    quarantine projection and keep the original column untouched.
    """
    if value is None:
        return None
    try:
        decoded = json.loads(
            value,
            parse_constant=lambda _constant: (_ for _ in ()).throw(ValueError()),
        )
        validate_intent(decoded)
    except (TypeError, ValueError, RecursionError):
        return None
    return decoded


def workflow_policy(
    *, format_version: object, asr: object, diarization: object, notes: object
) -> dict[str, object] | None:
    """Decode a persisted workflow policy, returning ``None`` to quarantine it."""
    format_version = persisted_format_version(format_version)
    if format_version is None:
        return None
    if format_version == LEGACY_STAGE_POLICY_FORMAT:
        return {
            "format_version": LEGACY_STAGE_POLICY_FORMAT,
            "asr": True,
            "diarization": True,
            "notes": True,
        }
    if format_version != STAGE_POLICY_FORMAT_VERSION:
        return None
    values = (asr, diarization, notes)
    if any(
        not (type(value) is bool or (type(value) is int and value in {0, 1})) for value in values
    ):
        return None
    return {
        "format_version": format_version,
        "asr": bool(asr),
        "diarization": bool(diarization),
        "notes": bool(notes),
    }


def policy_from_row(row: Any) -> dict[str, bool]:
    return {
        "asr": row["stage_asr_enabled"] == 1,
        "diarization": row["stage_diarization_enabled"] == 1,
        "notes": row["stage_notes_enabled"] == 1,
    }


def admission_from_row(row: Any) -> dict[str, object]:
    state = row["admission"]
    format_version = row["format_version"]
    response_format_version = persisted_format_for_response(format_version)
    if persisted_format_version(format_version) != STAGE_POLICY_FORMAT_VERSION:
        state = "disabled"
        reason = "unknown_admission_format"
    elif state not in STAGE_ADMISSION_STATES:
        # Unknown persisted gates are fail-closed and never decoded as enabled.
        state = "disabled"
        reason = "unknown_admission_state"
    else:
        reason = row["reason"]
    return {
        "state": state,
        "reason": reason,
        "format_version": response_format_version,
    }


def capabilities(*, admission: dict[str, object]) -> dict[str, object]:
    """Return format knowledge without advertising runtime readiness."""
    return {
        "contract_version": STAGE_POLICY_CONTRACT_VERSION,
        "format_version": STAGE_POLICY_FORMAT_VERSION,
        "supported": True,
        "admission": admission,
    }
