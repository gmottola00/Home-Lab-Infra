`LLMReranker.rerank` in `src/quaerium/rag/rerankers.py` builds a broken prompt. With one candidate the model never sees the question; with several, the instructions are repeated between the passages.

Find out why and fix it. The prompt must contain, in this order and once each: the instruction, the question, every passage with its index (`[0] ...`), the final request for the ordered indices. Do not change the wording or the public interface. Add tests.
