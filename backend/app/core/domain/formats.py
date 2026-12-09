"""Format rules for the values printed on LV panel devices.

These are business rules, not OCR rules: they say what a valid value looks like,
whoever produced it (OCR, LLM or a person). Fixing characters that OCR confuses
(O read instead of 0, etc.) is the OCR adapter's job, not this module's.

Templates: D = digit, L = uppercase letter, anything else must match literally.

Where each rule comes from:
- MLFB block lengths and option codes (letter + 2 digits): Siemens 3WA catalog.
- Digit/letter position inside the MLFB blocks, ID number, order number, yellow label:
  observed on the sample photos and the customer report only. Not confirmed by a spec.
A value that fails these rules is never dropped: it goes to the user for review.
"""

import re
from functools import cache

ORDER_NUMBER_TEMPLATE = "DDDDDDDDDD"
ID_NUMBER_TEMPLATE = "OE/DDDDDDDDDDDD"
MLFB_3WA_TEMPLATE = "3WADDDD-DLLDD-DLLD"
OPTION_CODE_TEMPLATE = "LDD"

IN_RATING_PATTERN = re.compile(r"[1-9]\d{2,3}A")
YELLOW_LABEL_PATTERN = re.compile(r"-QA\d{1,2} / -[A-Z]{2,4}\d{2}")


@cache
def _template_regex(template: str) -> re.Pattern[str]:
    parts = []
    for char in template:
        if char == "D":
            parts.append(r"\d")
        elif char == "L":
            parts.append("[A-Z]")
        else:
            parts.append(re.escape(char))
    return re.compile("".join(parts))


def matches_template(value: str, template: str) -> bool:
    return _template_regex(template).fullmatch(value) is not None


def is_valid_order_number(value: str) -> bool:
    """10 digits. The orders seen so far start with 7024, but that is not enforced."""
    return matches_template(value, ORDER_NUMBER_TEMPLATE)


def is_valid_id_number(value: str) -> bool:
    """Breaker ID number: OE/ followed by 12 digits (observed, not from a spec)."""
    return matches_template(value, ID_NUMBER_TEMPLATE)


def is_valid_mlfb(value: str) -> bool:
    """3WA product code without the option codes (block lengths from the catalog, D/L positions observed)."""
    return matches_template(value, MLFB_3WA_TEMPLATE)


def is_valid_mlfb_options(value: str) -> bool:
    """Option codes from the Z= line, space separated, without the Z= prefix."""
    codes = value.split(" ")
    return all(matches_template(code, OPTION_CODE_TEMPLATE) for code in codes)


def is_valid_in_rating(value: str) -> bool:
    """Rated current in amperes, e.g. 1000A."""
    return IN_RATING_PATTERN.fullmatch(value) is not None


def is_valid_yellow_label(value: str) -> bool:
    """Both lines of the yellow label, e.g. -QA1 / -ABC01 (observed; may differ between projects)."""
    return YELLOW_LABEL_PATTERN.fullmatch(value) is not None
