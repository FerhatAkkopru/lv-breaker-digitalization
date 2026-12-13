"""Format rules for the values printed on LV panel devices.

These are business rules, not OCR rules: they say what a valid value looks like,
whoever produced it (OCR, LLM or a person). Fixing characters that OCR confuses
(O read instead of 0, etc.) is the OCR adapter's job, not this module's.

Templates: D = digit, L = uppercase letter, anything else must match literally.

Where each rule comes from:
- MLFB block lengths and option codes (letter + 2 digits): Siemens 3WA catalog.
- Rated currents of the 3WA (630 A to 6300 A) and their code in the MLFB (3WA1106 -> 630 A,
  3WA1110 -> 1000 A, 3WA1350 -> 5000 A): Siemens 3WA catalog.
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
# The rated currents a 3WA is built for, by their two-digit code in the MLFB (positions 6-7: 3WA11[10]-...).
IN_RATING_CODES = {
    "06": 630, "08": 800, "10": 1000, "12": 1250, "16": 1600, "20": 2000,
    "25": 2500, "32": 3200, "40": 4000, "50": 5000, "63": 6300,
}
STANDARD_IN_RATINGS = frozenset(IN_RATING_CODES.values())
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
    """Rated current in amperes, one the 3WA is built for (e.g. 1000A; a misread 1008A is refused)."""
    return IN_RATING_PATTERN.fullmatch(value) is not None and int(value[:-1]) in STANDARD_IN_RATINGS


def rated_current_of_mlfb(mlfb: str) -> int | None:
    """The rated current an MLFB stands for, in amperes: 3WA1110-... -> 1000; None if it does not say."""
    if not is_valid_mlfb(mlfb):
        return None
    return IN_RATING_CODES.get(mlfb[5:7])


def is_valid_yellow_label(value: str) -> bool:
    """Both lines of the yellow label, e.g. -QA1 / -ABC01 (observed; may differ between projects)."""
    return YELLOW_LABEL_PATTERN.fullmatch(value) is not None
