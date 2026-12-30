In `src/quaerium/agents`, a session breaks when a run stops between a tool request and its result. The history keeps an assistant message with a `tool_use` block and no matching `tool_result`, and the Anthropic API rejects every later request of that session with a 400.

It happens in two ways: the user sends a new message while an approval is waiting, or the client disconnects while a tool is running.

Fix it so that every request sent to the model is valid: each assistant message with `tool_use` blocks is followed immediately by a user message whose content starts with one `tool_result` per block, with the same ids. For calls that never finished, send a result with `is_error: true` saying that the call was interrupted and its outcome is unknown. Do not lose the user's new message, and do not change histories that are already valid. Add tests.
