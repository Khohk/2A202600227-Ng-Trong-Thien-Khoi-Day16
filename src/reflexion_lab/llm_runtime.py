from __future__ import annotations
import json
import os
import time

from dotenv import load_dotenv
from openai import OpenAI

from .prompts import ACTOR_SYSTEM, EVALUATOR_SYSTEM, REFLECTOR_SYSTEM
from .schemas import JudgeResult, QAExample, ReflectionEntry
from .utils import normalize_answer

load_dotenv()

# Dùng dict rỗng — failure mode sẽ mặc định "wrong_final_answer" cho LLM thật
FAILURE_MODE_BY_QID: dict[str, str] = {}

_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        api_key = os.environ.get("CEREBRAS_API_KEY", "")
        if not api_key:
            raise ValueError("CEREBRAS_API_KEY not set in .env")
        _client = OpenAI(
            base_url="https://api.cerebras.ai/v1",
            api_key=api_key,
        )
    return _client


MODEL = os.environ.get("CEREBRAS_MODEL", "llama3.1-8b")


def _chat(system: str, user: str) -> tuple[str, int, int]:
    """Gọi API và trả về (content, total_tokens, latency_ms)."""
    client = _get_client()
    t0 = time.monotonic()
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.0,
    )
    latency_ms = int((time.monotonic() - t0) * 1000)
    tokens = response.usage.total_tokens if response.usage else 0
    content = response.choices[0].message.content or ""
    return content.strip(), tokens, latency_ms


def actor_answer(
    example: QAExample,
    attempt_id: int,
    agent_type: str,
    reflection_memory: list[str],
) -> tuple[str, int, int]:
    context_text = "\n\n".join(
        f"[{c.title}]\n{c.text}" for c in example.context
    )
    reflection_section = ""
    if reflection_memory:
        notes = "\n".join(f"- {r}" for r in reflection_memory)
        reflection_section = f"\n\nReflection notes from previous attempts:\n{notes}"

    user_msg = (
        f"Context:\n{context_text}"
        f"{reflection_section}"
        f"\n\nQuestion: {example.question}"
        f"\n\nAnswer:"
    )
    content, tokens, latency_ms = _chat(ACTOR_SYSTEM, user_msg)
    return content, tokens, latency_ms


def evaluator(
    example: QAExample,
    answer: str,
) -> tuple[JudgeResult, int, int]:
    user_msg = (
        f"Question: {example.question}\n"
        f"Gold answer: {example.gold_answer}\n"
        f"Predicted answer: {answer}\n\n"
        f"Evaluate:"
    )
    content, tokens, latency_ms = _chat(EVALUATOR_SYSTEM, user_msg)

    try:
        start = content.find("{")
        end = content.rfind("}") + 1
        data = json.loads(content[start:end])
        judge = JudgeResult(
            score=int(data.get("score", 0)),
            reason=data.get("reason", ""),
            missing_evidence=data.get("missing_evidence", []),
            spurious_claims=data.get("spurious_claims", []),
        )
    except Exception:
        # Fallback nếu LLM không trả đúng JSON
        correct = normalize_answer(example.gold_answer) == normalize_answer(answer)
        judge = JudgeResult(
            score=1 if correct else 0,
            reason="Fallback: normalized string comparison (JSON parse failed)",
        )

    return judge, tokens, latency_ms


def reflector(
    example: QAExample,
    attempt_id: int,
    judge: JudgeResult,
) -> tuple[ReflectionEntry, int, int]:
    missing = ", ".join(judge.missing_evidence) if judge.missing_evidence else "none"
    user_msg = (
        f"Question: {example.question}\n"
        f"Gold answer: {example.gold_answer}\n"
        f"Attempt {attempt_id} was wrong.\n"
        f"Evaluator reason: {judge.reason}\n"
        f"Missing evidence: {missing}\n\n"
        f"Provide reflection:"
    )
    content, tokens, latency_ms = _chat(REFLECTOR_SYSTEM, user_msg)

    try:
        start = content.find("{")
        end = content.rfind("}") + 1
        data = json.loads(content[start:end])
        entry = ReflectionEntry(
            attempt_id=attempt_id,
            failure_reason=data.get("failure_reason", judge.reason),
            lesson=data.get("lesson", ""),
            next_strategy=data.get("next_strategy", ""),
        )
    except Exception:
        entry = ReflectionEntry(
            attempt_id=attempt_id,
            failure_reason=judge.reason,
            lesson="Re-read all context passages and complete all reasoning hops.",
            next_strategy="Identify each hop explicitly before writing the final answer.",
        )

    return entry, tokens, latency_ms
