# Empty Input Handling Skill

## Purpose
Handle edge cases where input data is empty or None before attempting repair logic.

## Rules
1. **Check emptiness first**: Before any repair, verify input is not empty/None
2. **Return matching empty results**: If input is empty, return result matching function's contract:
   - Empty list → return `[]`
   - Empty dict → return `{}`
   - None contract → return `None`
3. **Preserve empty vs missing distinction**: Explicitly keep None distinct from missing key in settings
4. **Timestamp handling**: Convert timezone-aware timestamps to UTC before emptiness checks
5. **Money calculations**: Use Decimal with ROUND_HALF_UP even with empty inputs
6. **Name normalization**: Apply NFC and casefold before emptiness checks
7. **Pagination**: Return empty past the end of data
8. **Edge case priority**: Address edge_empty, edge_order, edge_window failure families first

## Failure Family Patterns
- **edge_empty**: Input validation fails when data is empty/None
- **edge_order**: Sorting/sequence issues with edge values
- **edge_window**: Boundary/range problems in sliding windows

## Example Pattern from Dev Context
```python
def repair_function(data):
    # Check emptiness first
    if not data:
        return []  # or {} or None based on contract
    
    # Normal processing for non-empty input
    # ...
```

## Application
Apply these checks before any Python function repair to prevent evaluator suite failures on edge cases.