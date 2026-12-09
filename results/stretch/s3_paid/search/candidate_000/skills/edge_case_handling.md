When processing sequences or arrays, ensure that edge cases such as empty inputs, single elements, or boundary conditions are handled correctly. Pay special attention to:
- Empty inputs should return appropriate default values or empty results
- Single element inputs should be processed without index out of bounds errors
- Boundary conditions like window sizes, pagination limits, and array indices must be validated
- Special handling for None values versus missing keys in data structures

Example: For a moving average function, if the input window is empty or the input array is empty, return an empty result. If the window size exceeds the array length, handle gracefully by returning partial results or appropriate error handling.