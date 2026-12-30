When the GPU machine is off, `ModelCatalog.resolve()` silently swaps a local model for the Claude fallback. A user who picked a local model can get a Claude answer without noticing. Ask first. Backend only, do not touch `web/`.

- `src/jarvis/agent/models.py`: `resolve(model, *, allow_fallback: bool = False)`. When a local model is not available, return the fallback only with `allow_fallback=True`, otherwise raise a new `ModelUnavailableError` with attributes `requested` and `fallback`. Claude models never need consent.
- `src/jarvis/api/routers/chat.py`: the `/api/chat` body accepts `allow_fallback` (default false). Without consent, the stream is a single event named `model_unavailable` with data `{"type": "model_unavailable", "requested": ..., "fallback": ...}`. Nothing runs: no model call, and no turn is stored in the session.
- With `allow_fallback: true` the fallback answers as it does today.

Update the existing tests and add new ones.
