"""
Apply channel min/max price formulas to product channel entries when configured on the channel.
"""

from __future__ import annotations

import math
from typing import Any

from models.product import normalize_channel_entry_value
from services.redis_service import RedisService
from utils.logging_config import get_logger
from utils.price_formula_validation import evaluate_price_formula
from vat_data import get_vat_rate

logger = get_logger(__name__)
redis_service = RedisService()


def _parse_pa_to_float(pa: Any) -> float:
    if pa is None:
        return 0.0
    if isinstance(pa, (int, float)):
        return float(pa)
    s = str(pa).strip()
    if not s:
        return 0.0
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return 0.0


def _commission_percentage(channel: dict[str, Any], category_id: str | None) -> float:
    """Base category commission percentage; price-tier overrides in the UI are not applied here."""
    if category_id is None or category_id == "":
        return 0.0
    commisions = channel.get("commisions") or {}
    if not isinstance(commisions, dict):
        return 0.0
    entry = commisions.get(str(category_id))
    if not isinstance(entry, dict):
        return 0.0
    pct = entry.get("percentage")
    try:
        return float(pct if pct is not None else 0)
    except (TypeError, ValueError):
        return 0.0


def _formula_variables(product: dict[str, Any], channel: dict[str, Any]) -> dict[str, float]:
    raw_cat = product.get("category_id")
    category_key = str(raw_cat) if raw_cat is not None and raw_cat != "" else ""
    cat_for_comm = str(raw_cat) if raw_cat is not None and raw_cat != "" else None
    country_raw = channel.get("country")
    country = str(country_raw).strip() if country_raw else ""
    return {
        "Price": _parse_pa_to_float(product.get("pa")),
        "VAT": float(get_vat_rate(category_key, country)),
        "Commission": _commission_percentage(channel, cat_for_comm),
    }


def _channel_has_any_formula(channel_doc: dict[str, Any]) -> bool:
    mn = channel_doc.get("min_price_formula") or ""
    mx = channel_doc.get("max_price_formula") or ""
    return bool(str(mn).strip()) or bool(str(mx).strip())


def apply_channel_formula_prices(
    product_data: dict[str, Any],
    *,
    channels_list: list[dict[str, Any]] | None = None,
) -> None:
    """
    For each product channel whose channel definition has a min and/or max price formula, replace
    that entry with a normalized dict and set min_price / max_price from evaluated formulas.
    Entries are unchanged when the channel has no formulas (preserves bool/scalar shape in storage).
    Skipped entirely when the product has no purchase price (pa) — formulas would evaluate to 0.
    """
    channels = product_data.get("channels")
    if not isinstance(channels, dict) or not channels:
        return

    pa_raw = product_data.get("pa")
    if pa_raw is None or not str(pa_raw).strip():
        return

    if channels_list is None:
        channels_list, _ = redis_service.get_channels()

    by_name: dict[str, dict[str, Any]] = {}
    for ch in channels_list:
        name = ch.get("name")
        if isinstance(name, str) and name:
            by_name[name] = ch

    for channel_name, entry in list(channels.items()):
        channel_doc = by_name.get(channel_name)
        if not channel_doc or not _channel_has_any_formula(channel_doc):
            continue

        try:
            base = normalize_channel_entry_value(entry)
        except ValueError:
            logger.warning(
                "Skipping channel formula apply for %s on product: invalid channel entry %r",
                channel_name,
                entry,
            )
            continue

        vars_map = _formula_variables(product_data, channel_doc)
        updated: dict[str, bool | float] = {
            "enabled": base["enabled"],
            "min_price": base["min_price"],
            "max_price": base["max_price"],
        }

        min_formula = str(channel_doc.get("min_price_formula") or "").strip()
        if min_formula:
            try:
                v = evaluate_price_formula(min_formula, vars_map)
                if math.isfinite(v):
                    updated["min_price"] = float(v)
            except (ValueError, KeyError, ZeroDivisionError, TypeError) as e:
                logger.warning(
                    "min_price_formula failed for channel %s: %s",
                    channel_name,
                    e,
                )
        else:
            updated["min_price"] = 0

        max_formula = str(channel_doc.get("max_price_formula") or "").strip()
        if max_formula:
            try:
                v = evaluate_price_formula(max_formula, vars_map)
                if math.isfinite(v):
                    updated["max_price"] = float(v)
            except (ValueError, KeyError, ZeroDivisionError, TypeError) as e:
                logger.warning(
                    "max_price_formula failed for channel %s: %s",
                    channel_name,
                    e,
                )
        else:
            updated["max_price"] = 1000

        channels[channel_name] = updated
