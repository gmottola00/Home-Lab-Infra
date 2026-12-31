Expose what the model catalog already knows about the GPU machine. Backend only, do not touch `web/`.

In `src/jarvis/agent/models.py`:
- `ModelInfo` gets `backend: str = ""`, the full route from the gateway's `/model/info`, for example `ollama_chat/qwen3:30b`. Empty without a gateway.
- New frozen dataclasses `Resident(name: str, vram_bytes: int)` and `GpuState(url: str, up: bool, checked_at: str | None, resident: list[Resident])`. `vram_bytes` is `size_vram` from Ollama's `/api/ps`, 0 when missing. `checked_at` is the ISO time of the last probe.
- `async def gpu(self) -> GpuState | None` on `ModelCatalog`: the last probe, using the existing cache; None when no `ollama_url` is set; `resident` is empty when the machine is off.

In `src/jarvis/api/routers/health.py`, `GET /api/models` adds `gateway` (true when a gateway URL is set) and `gpu` (the state above as an object, or null). Update the existing tests and add new ones.
