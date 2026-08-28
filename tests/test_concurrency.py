"""
tests/test_concurrency.py — Regression guard for the Phase 2 blocking-call
bug: fires several concurrent requests at /api/v1/guru/ask with an
artificially delayed mocked LLM call and asserts they complete concurrently
(wall time close to one request's delay), not serialized (N * delay).

If groq_client/client.py's async LLM call were ever swapped back for a
blocking sync call (or `await`ed incorrectly), this would start failing
with elapsed time scaling with request count.
"""
from __future__ import annotations

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor

from tests.conftest import auth_headers, make_student

N_REQUESTS = 5
DELAY_SECONDS = 0.4


def test_concurrent_ask_requests_do_not_serialize(app_client):
    client, mongo, pipeline_holder = app_client
    for i in range(N_REQUESTS):
        mongo.add_student(make_student(student_id=f"stu-conc-{i}", email=f"conc{i}@test.com"))

    async def slow_generate(system_prompt, history, user_message):
        await asyncio.sleep(DELAY_SECONDS)
        return (
            "Arjuna was the third Pandava, a great warrior known for his skill with the bow. "
            "📖 From: Bhagavad Gita — Chapter 1"
        )

    pipeline_holder[0]._llm.generate_with_history = slow_generate

    def fire(i: int):
        return client.post(
            "/api/v1/guru/ask",
            json={"question": "Who is Arjuna?", "language": "en"},
            headers=auth_headers(f"stu-conc-{i}"),
        )

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=N_REQUESTS) as pool:
        results = list(pool.map(fire, range(N_REQUESTS)))
    elapsed = time.perf_counter() - start

    assert all(r.status_code == 200 for r in results), [r.text for r in results if r.status_code != 200]
    serial_time = DELAY_SECONDS * N_REQUESTS
    assert elapsed < serial_time * 0.6, (
        f"{N_REQUESTS} concurrent requests with a {DELAY_SECONDS}s mocked LLM call took "
        f"{elapsed:.2f}s (serial would be ~{serial_time:.2f}s) — looks like they serialized "
        "instead of running concurrently."
    )
