## Edge Case Handling

This skill addresses common edge case failures in function implementations:

1. **Empty Input Handling** (`edge_empty`): Functions must gracefully handle empty or null inputs without crashing. For example, when processing a list, ensure the function returns an appropriate default value (like an empty list or zero) rather than throwing an exception.

2. **Order Sensitivity** (`edge_order`): Functions should not depend on the order of inputs or operations. When deduplicating or sorting, ensure deterministic behavior regardless of input order.

3. **Window Boundary Conditions** (`edge_window`): Functions involving time windows or sliding windows must correctly handle boundary conditions such as start/end of window, partial windows, and empty windows.

### Examples
- For `edge_empty`: If a function expects a list but receives `None`, it should return `[]` instead of crashing.
- For `edge_order`: When deduplicating items, the result should be the same regardless of input order.
- For `edge_window`: A moving average function should return `None` or a default for windows with insufficient data.
