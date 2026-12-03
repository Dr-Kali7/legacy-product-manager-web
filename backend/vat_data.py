"""
VAT data for the EU rates for the different product classes.
"""

import json
import os

TAXONOMY_TO_VAT_CLASS_FILE_PATH = os.path.join(
    os.path.dirname(__file__), "taxonomy_to_vat_class.json"
)

with open(TAXONOMY_TO_VAT_CLASS_FILE_PATH, encoding="utf-8") as f:
    TAXONOMY_TO_VAT_CLASS = json.load(f)

VAT_PRODUCT_CLASSES = [
    "COSMETICS_NON_ESSENTIAL",
    "HYGIENE_ESSENTIAL",
    "PERSONAL_CARE_ELECTRICAL",
    "HOME_STANDARD_GOODS",
    "HOME_ELECTRICAL_EQUIPMENT",
    "GARDEN_STANDARD_GOODS",
    "STANDARD_GOODS_FALLBACK",
]

VAT_CONFIG_BY_COUNTRY = {
    "FR": {
        "RATES": {
            "STANDARD": 20,
            "REDUCED": 5.5,
            "INTERMEDIATE": 10,
            "SUPER_REDUCED": 2.1,
        },
        "RULES": {
            "COSMETICS_NON_ESSENTIAL": "STANDARD",
            "HYGIENE_ESSENTIAL": "REDUCED",
            "PERSONAL_CARE_ELECTRICAL": "STANDARD",
            "HOME_STANDARD_GOODS": "STANDARD",
            "GARDEN_STANDARD_GOODS": "STANDARD",
            "HOME_ELECTRICAL_EQUIPMENT": "STANDARD",
            "STANDARD_GOODS_FALLBACK": "STANDARD",
        },
        "SOURCES": {"RATES": "EU Commission VAT Rates / TEDB + French official VAT rate pages"},
    },
    "DE": {
        "RATES": {"STANDARD": 19, "REDUCED": 7},
        "RULES": {
            "COSMETICS_NON_ESSENTIAL": "STANDARD",
            "HYGIENE_ESSENTIAL": "REDUCED",
            "PERSONAL_CARE_ELECTRICAL": "STANDARD",
            "HOME_STANDARD_GOODS": "STANDARD",
            "GARDEN_STANDARD_GOODS": "STANDARD",
            "HOME_ELECTRICAL_EQUIPMENT": "STANDARD",
            "STANDARD_GOODS_FALLBACK": "STANDARD",
        },
        "SOURCES": {"RATES": "EU Commission VAT Rates / TEDB"},
    },
    "IT": {
        "RATES": {"STANDARD": 22, "REDUCED": 10, "REDUCED_LOW": 5, "SUPER_REDUCED": 4},
        "RULES": {
            "COSMETICS_NON_ESSENTIAL": "STANDARD",
            "HYGIENE_ESSENTIAL": "REDUCED",
            "PERSONAL_CARE_ELECTRICAL": "STANDARD",
            "HOME_STANDARD_GOODS": "STANDARD",
            "GARDEN_STANDARD_GOODS": "STANDARD",
            "HOME_ELECTRICAL_EQUIPMENT": "STANDARD",
            "STANDARD_GOODS_FALLBACK": "STANDARD",
        },
        "SOURCES": {"RATES": "EU Commission VAT Rates / TEDB"},
    },
    "ES": {
        "RATES": {"STANDARD": 21, "REDUCED": 10, "SUPER_REDUCED": 4},
        "RULES": {
            "COSMETICS_NON_ESSENTIAL": "STANDARD",
            "HYGIENE_ESSENTIAL": "SUPER_REDUCED",
            "PERSONAL_CARE_ELECTRICAL": "STANDARD",
            "HOME_STANDARD_GOODS": "STANDARD",
            "GARDEN_STANDARD_GOODS": "STANDARD",
            "HOME_ELECTRICAL_EQUIPMENT": "STANDARD",
            "STANDARD_GOODS_FALLBACK": "STANDARD",
        },
        "SOURCES": {"RATES": "EU Commission VAT Rates / TEDB"},
    },
    "NL": {
        "RATES": {"STANDARD": 21, "REDUCED": 9, "ZERO": 0},
        "RULES": {
            "COSMETICS_NON_ESSENTIAL": "STANDARD",
            "HYGIENE_ESSENTIAL": "REDUCED",
            "PERSONAL_CARE_ELECTRICAL": "STANDARD",
            "HOME_STANDARD_GOODS": "STANDARD",
            "GARDEN_STANDARD_GOODS": "STANDARD",
            "HOME_ELECTRICAL_EQUIPMENT": "STANDARD",
            "STANDARD_GOODS_FALLBACK": "STANDARD",
        },
        "SOURCES": {"RATES": "Belastingdienst VAT rates page"},
    },
    "BE": {
        "RATES": {"STANDARD": 21, "REDUCED": 6, "INTERMEDIATE": 12},
        "RULES": {
            "COSMETICS_NON_ESSENTIAL": "STANDARD",
            "HYGIENE_ESSENTIAL": "STANDARD",
            "PERSONAL_CARE_ELECTRICAL": "STANDARD",
            "HOME_STANDARD_GOODS": "STANDARD",
            "GARDEN_STANDARD_GOODS": "STANDARD",
            "HOME_ELECTRICAL_EQUIPMENT": "STANDARD",
            "STANDARD_GOODS_FALLBACK": "STANDARD",
        },
        "SOURCES": {"RATES": "EU Commission VAT Rates / TEDB"},
    },
    "AT": {
        "RATES": {"STANDARD": 20, "REDUCED": 10, "INTERMEDIATE": 13},
        "RULES": {
            "COSMETICS_NON_ESSENTIAL": "STANDARD",
            "HYGIENE_ESSENTIAL": "STANDARD",
            "PERSONAL_CARE_ELECTRICAL": "STANDARD",
            "HOME_STANDARD_GOODS": "STANDARD",
            "GARDEN_STANDARD_GOODS": "STANDARD",
            "HOME_ELECTRICAL_EQUIPMENT": "STANDARD",
            "STANDARD_GOODS_FALLBACK": "STANDARD",
        },
        "SOURCES": {"RATES": "EU Commission VAT Rates / TEDB"},
    },
    "PT": {
        "RATES": {"STANDARD": 23, "REDUCED": 6, "INTERMEDIATE": 13},
        "RULES": {
            "COSMETICS_NON_ESSENTIAL": "STANDARD",
            "HYGIENE_ESSENTIAL": "STANDARD",
            "PERSONAL_CARE_ELECTRICAL": "STANDARD",
            "HOME_STANDARD_GOODS": "STANDARD",
            "GARDEN_STANDARD_GOODS": "STANDARD",
            "HOME_ELECTRICAL_EQUIPMENT": "STANDARD",
            "STANDARD_GOODS_FALLBACK": "STANDARD",
        },
        "SOURCES": {"RATES": "EU Commission VAT Rates / TEDB"},
    },
    "IE": {
        "RATES": {
            "STANDARD": 23,
            "REDUCED": 13.5,
            "REDUCED_LOW": 9,
            "SUPER_REDUCED": 4.8,
        },
        "RULES": {
            "COSMETICS_NON_ESSENTIAL": "STANDARD",
            "HYGIENE_ESSENTIAL": "STANDARD",
            "PERSONAL_CARE_ELECTRICAL": "STANDARD",
            "HOME_STANDARD_GOODS": "STANDARD",
            "GARDEN_STANDARD_GOODS": "STANDARD",
            "HOME_ELECTRICAL_EQUIPMENT": "STANDARD",
            "STANDARD_GOODS_FALLBACK": "STANDARD",
        },
        "SOURCES": {"RATES": "EU Commission VAT Rates / TEDB"},
    },
}


def get_vat_rate(category_code: str, country: str) -> float:
    """Get the VAT rate for a given category code and country.

    Args:
        category_code (str): The category code to get the VAT rate (google taxonomy category code).
        country (str): The country to get the VAT rate for (ISO 3166-1 alpha-2 code).

    Returns:
        float: The VAT rate for the given category code and country in percentage.
    """
    country = country.upper()
    country_config: dict | None = VAT_CONFIG_BY_COUNTRY.get(country)
    if not country_config:
        return 20  # Default to standard rate for unknown countries
    vat_class = TAXONOMY_TO_VAT_CLASS.get(category_code)
    if not vat_class and "-" in category_code:
        vat_class = TAXONOMY_TO_VAT_CLASS.get(category_code.split("-", 1)[0])
    if not vat_class:
        return 20  # Default to standard rate for unknown categories
    rule: str = country_config["RULES"].get(vat_class)
    if not rule:
        return 20  # Default to standard rate for unknown rules
    rate: float = country_config["RATES"].get(rule)
    if not rate:
        return 20  # Default to standard rate for unknown rates
    return rate
