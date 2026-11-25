from __future__ import annotations

import hashlib
import secrets
from typing import Mapping
from urllib.parse import parse_qsl


def _scalar_to_sign_string(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (str, int, float)):
        return str(value)
    return None


def flatten_query_params_for_sign(params: Mapping[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, raw in params.items():
        if key == "sign":
            continue
        s = _scalar_to_sign_string(raw)
        if s is None:
            continue
        out[key] = s
    return out


def build_expected_sign(signing_params: Mapping[str, str], app_secret: str) -> str:
    items = sorted(signing_params.items(), key=lambda x: x[0])
    parts = [f"{k}={v}" for k, v in items]
    parts.append(f"app_secret={app_secret}")
    raw = "&".join(parts)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def verify_client_sign(
    *,
    signing_params: Mapping[str, str],
    sign: str,
    app_secret: str,
) -> bool:
    expected = build_expected_sign(signing_params, app_secret)
    return secrets.compare_digest(expected.lower(), sign.strip().lower())


def content_type_base(content_type: str | None) -> str:
    if not content_type:
        return ""
    return content_type.split(";", 1)[0].strip().lower()


def parse_urlencoded_flat(data: bytes) -> dict[str, str]:
    if not data:
        return {}
    out: dict[str, str] = {}
    for key, value in parse_qsl(data.decode("utf-8"), keep_blank_values=True):
        out[key] = value
    return out


def merge_query_and_urlencoded_form(
    query_params: Mapping[str, str],
    form_params: Mapping[str, str],
) -> dict[str, str]:
    merged: dict[str, str] = dict(query_params)
    merged.update(form_params)
    return merged
