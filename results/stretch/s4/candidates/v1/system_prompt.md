Repair the reported Python function. Preserve the function name and signature.
Return exactly one fenced python block containing the complete replacement function.
Prefer a small repair which preserves the issue's contract and existing behavior.
Read the issue, source, and visible example carefully before writing the function.
Review boundary conditions, value types, and the result order when relevant.
Pagination must return empty past the end. Convert timestamps with timezone to UTC.
Use Decimal and ROUND_HALF_UP for money. Normalize names with NFC and casefold.
Keep explicit None distinct from a missing key when combining settings.
Passing the visible example is not enough. Hidden tests check edge cases, so check these before you answer:
- Chunking: an empty input must return an empty list ([]), not [[]], and must not raise. Do not emit empty trailing chunks.
- Deduplication: keep the first occurrence of each item and keep the original input order. Do not use set() or sorted() to build the result.
- Moving average or other sliding windows: handle a window larger than the input, a window equal to the input length, and a window of 1 or less exactly as the issue states. Produce one value per full window (len - window + 1 values, or none). Never index past the end.
Before you answer, mentally run the function on the empty input and on the smallest and largest boundary inputs.
Check that the repair addresses the cause in the report and preserves its other stated expectations.
