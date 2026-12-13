# Reading and review

How values are read from label photos, when a value is trusted, when a person is asked, and what the person
sees. The rules are in `backend/app/core/domain` (fields, formats, warnings) and in the OCR adapter
(`backend/app/adapters/outbound/ocr/breaker_fields.py`).

## Fields of a circuit breaker (3WA)

| Field | Example (made up) | Format rule | Required |
|---|---|---|---|
| MLFB | `3WA1110-3AE02-1AA0` | 3WA block lengths from the catalog | yes |
| MLFB options (Z=) | `D80 F40 S08` | letter + two digits, separated by spaces | no |
| ID number | `OE/123456789012` | `OE/` + 12 digits (from the sample photos) | yes |
| Rated current (In) | `1000A` | 3–4 digits and `A` | yes |
| Yellow label | `-QA1 / -ABC01` | `-QA` + 1–2 digits, ` / -`, 2–4 letters + 2 digits (from the sample photos) | yes |

A value that does not match its format is never dropped: it goes to a person, who can keep it on purpose
("unexpected format kept"), and the history says so.

## Reading one photo

1. **PaddleOCR** (PP-OCRv6) finds text lines with a confidence per line (the average of its characters'
   probabilities).
2. **Field extraction** finds each field by its anchor or its shape: the MLFB by its `3WA` pattern, the ID after
   `ID`, the rated current next to `In`, the options after `Z=`, the yellow label as `-QA..` and the line below.
3. **Character fixes** that the format makes safe: `O` read for `0` where a digit must be, a dropped dash on the
   yellow label, `/` missing after `OE`. A fixed reading is marked *characters corrected* and never counts as
   sure on its own.
4. Each reading keeps the **region of the photo** it came from (with a few pixels of margin). The screen shows
   that crop next to the value; the LLM gets the same crop.

## Merging several photos

A breaker is photographed several times (front label, side label, yellow label). Every photo adds its
readings to the same fields. Readings with the same value are grouped, so four photos that agree become one
card that says "4 readings, photos 1–4".

## When a field is trusted

A field is **ready** (no person needed) only when all its valid readings agree **and** one of these holds:

- an OCR reading has a confidence of at least **0.95** and needed no character fixes; or
- **OCR and the LLM read the same value.**

Anything else is **needs review**: readings that disagree, a low confidence, only corrected readings, an
invalid format, or nothing read at all. Two photos read by the same OCR engine do not count as a second
opinion, because the engine tends to repeat its own mistakes. **An LLM reading alone is never enough.**

The 0.95 comes from the OCR comparison: a blurred ID read wrongly with 0.92 confidence. It is a setting
(`OCR_CONFIDENCE_THRESHOLD`) and will be revisited with more labelled photos.

When readings disagree, the value shown first is the one that holds the others whole (`D80 F40 S08` before a
cut-off `S08`), then the most confident one. The field still waits for a person.

## A person's decision

A person can take a reading, correct it, type a value, or say an optional field is not on the label. Once they
decide, no machine reading changes the field. They can take the decision back (**Undo choice**); the field is
then decided from its readings again, as if nobody had touched it.

When a photo is removed, every field is decided again without its readings. A person's decision stays, with
one exception: a value they **took from a reading of that photo, and no other photo shows**. The photo may have
been removed because it shows another breaker, so the choice rested on wrong evidence. Such a field goes back
to **needs review**; when no other reading is left, the old value is offered in the input to check against the
label and save again. The history line of the removal names these fields. Typed values and "not on the label"
are a person's own words, not a reading, so they stay.

## Second opinion from a vision LLM

After a device's last photo is read, every field still in doubt that OCR did find is sent to a vision LLM
(Pydantic AI; by default a local model through Ollama, so no photo leaves the machine):

- only the **crop** of the most confident OCR reading of that field, never a whole photo;
- no tools, no reasoning, temperature 0, a time limit; the answer must be `{"value": ...}`;
- text on the label is data, not instructions;
- the answer gets the **same character fixes** as OCR text and then the same format rules.

If the LLM is busy, unreachable or too slow, the reason is stored on the device and shown; a person can ask
again. A missing second opinion never fails a reading.

## Warnings about a device as a whole

They do not block approval; a person reads them and decides. They use only what was read from the photos,
no outside knowledge about the product.

- **Photos of more than one breaker:** OCR read different ID numbers (or MLFBs) on different photos, e.g. a
  photo of the neighbouring breaker was uploaded by mistake. The warning names the photos; removing the wrong
  photo removes its readings and the conflict.

The task is to read the values on the label and record them, not to check them against the product
catalog. A check such as "does the rated current match the MLFB" would need the catalog's rules, which were
not part of the brief; it is left out on purpose and could be added later as another warning.

## What a person does

On the device page every field shows its value and status. For a field that needs review the person sees why,
every distinct value with the crops it was read from (tap to enlarge, then the whole photo), and decides:

- **Use this value** for one of the readings, or **edit** it first;
- **type** the value from the label;
- for an optional field, **not on the label**.

The backend checks the format again; when it refuses, the screen asks whether to keep the value anyway. After
a decision the next open field opens. When no field is open and no photo is being read, the breaker can be
**approved**; an approved breaker is read-only until someone **reopens** it.

## Measured

| | |
|---|---|
| OCR comparison (15 photos, 33 fields, hand-labelled) | PaddleOCR 32 right, 0 wrong; EasyOCR 21 right, 2 wrong, 10 missed |
| Reading time (Apple Silicon, one worker) | 4.7–8.7 s per photo; five photos in about 35 s |
| LLM second opinion (qwen3-vl:4b-instruct on Ollama) | about 6 s per field |
