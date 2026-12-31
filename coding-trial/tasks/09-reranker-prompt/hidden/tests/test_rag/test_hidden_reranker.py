"""The reranker's prompt: everything once, in order."""

from __future__ import annotations

import pytest

from quaerium.rag.rerankers import LLMReranker


class Recorder:
    def __init__(self, answer: str) -> None:
        self.answer, self.prompts = answer, []

    def generate(self, prompt: str, **_: object) -> str:
        self.prompts.append(prompt)
        return self.answer


@pytest.mark.parametrize("count", [1, 2, 4])
def test_the_prompt_has_each_part_once_and_in_order(count: int) -> None:
    llm = Recorder("0")
    passages = [{"text": f"passage-{i}"} for i in range(count)]
    LLMReranker(llm).rerank("why is it red", passages, top_k=count)
    (prompt,) = llm.prompts
    parts = ["Ordina i seguenti", "why is it red", "Passaggi:", *(f"[{i}] passage-{i}" for i in range(count)), "Restituisci"]
    assert [prompt.count(p) for p in parts] == [1] * len(parts)
    assert [prompt.index(p) for p in parts] == sorted(prompt.index(p) for p in parts)


def test_the_models_order_is_followed() -> None:
    passages = [{"text": t} for t in "abc"]
    assert LLMReranker(Recorder("2, 0, 1")).rerank("q", passages, top_k=2) == [{"text": "c"}, {"text": "a"}]
