In `src/quaerium/agents`, let a tool ask the user a question. This is the hardest task: read `runner.py`, `policy.py`, `nodes/gate.py`, `nodes/act.py` and `types.py` first.

- `RiskLevel.ASK = "ask"`: the tool never runs. The run suspends like an approval does, and the user's answer becomes the tool's result.
- `Decision.ASK`: `PolicyGate.decide(RiskLevel.ASK)` always returns it, whatever the policy options, and `needs_human` is true for it.
- On suspension the runner emits a new event `QuestionRequiredEvent` (`type` is `"question_required"`, then `run_id`, `tool`, `args`, `why`), exported from `quaerium.agents`. `pending_approval()` returns a dict with `kind` equal to `"question"` for these and `"approval"` for approvals.
- `AgentRunner.resume(session_id, run_id, *, approved: bool | None = None, answer: Any = None)`. A string answer is passed to the model as it is; anything else as JSON (`{"choice": "b"}`). The events after a resume are the usual `tool_call`, `tool_result`, `token`, `done`.
- Approving a question, or answering an approval, yields an `error` event and leaves the run waiting.
- `on_suspend` is not called for questions.
- `POST /api/approvals/{run_id}` accepts `answer` as an alternative to `approved`.

Approvals must keep working exactly as before. Add tests.
