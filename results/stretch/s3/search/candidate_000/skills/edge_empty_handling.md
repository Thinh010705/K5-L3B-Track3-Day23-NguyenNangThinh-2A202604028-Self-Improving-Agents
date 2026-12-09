# Edge Empty Handling

## Problem
The model fails evaluator suites when processing edge cases with empty inputs, consistently returning `passed: false` with `failed_tags: ["edge_empty"]`. The pattern repeats 3 times across evaluator runs while visible suites pass.

## Root Cause
The system prompt does not provide explicit handling for empty collections, empty strings, or null values before function repair. When the reported function operates on data that could be empty, the model attempts repair without checking boundary conditions, leading to incorrect outputs.

## Instruction
Before repairing any reported Python function:
1. Check if the input data (lists, dicts, strings) is empty or None.
2. If empty, return an appropriate empty result matching the function's contract (e.g., empty list, empty dict, None).
3. Only proceed with normal repair logic if input is non-empty.
4. Explicitly preserve the distinction between an empty collection and a missing key in settings.

## Example
- Input: `[]` → Output: `[]`
- Input: `""` → Output: `""`
- Input: `None` (where collection expected) → Output: `[]` or `None` based on function signature

## Boundary Conditions
- Pagination must return empty past the end.
- Convert timestamps with timezone to UTC before checking emptiness.
- Use Decimal and ROUND_HALF_UP for money calculations even with empty inputs.
- Normalize names with NFC and casefold before emptiness checks.