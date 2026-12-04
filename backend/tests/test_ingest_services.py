import io
import json
import math
import urllib.error
from email.message import Message

import pytest

from ingest.embeddings import (
    EmbeddingCache,
    EmbeddingError,
    FakeEmbedder,
    GeminiEmbedder,
    embed_all,
    embedding_text,
    get_embedder,
)
from ingest.http import HttpError, post_json
from ingest.llm_fallback import GeminiClient, LlmError, recover_sections
from ingest.sectionize import sectionize_text
from tests.ingest_fixtures import SAMPLE_ACT


# ================================================================ http helper
class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return json.dumps(self._payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_error(code, retry_after=None):
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)
    return urllib.error.HTTPError("http://x", code, "err", headers, io.BytesIO(b"details"))


def scripted_opener(steps):
    calls = {"n": 0}

    def opener(request, timeout=0):
        step = steps[min(calls["n"], len(steps) - 1)]
        calls["n"] += 1
        if isinstance(step, Exception):
            raise step
        return FakeResponse(step)

    return opener, calls


def test_post_json_retries_rate_limits_with_growing_waits():
    opener, calls = scripted_opener([http_error(429), http_error(503), {"ok": True}])
    waits = []
    assert post_json("http://x", {}, opener=opener, sleep=waits.append) == {"ok": True}
    assert calls["n"] == 3 and waits == [1.0, 2.0]


def test_post_json_respects_retry_after():
    opener, _ = scripted_opener([http_error(429, retry_after=7), {"ok": 1}])
    waits = []
    post_json("http://x", {}, opener=opener, sleep=waits.append)
    assert waits == [7.0]


def test_post_json_does_not_retry_a_real_mistake():
    opener, calls = scripted_opener([http_error(400)])
    with pytest.raises(HttpError) as err:
        post_json("http://x", {}, opener=opener, sleep=lambda s: None)
    assert err.value.status == 400 and calls["n"] == 1


def test_post_json_gives_up_after_the_retries():
    opener, calls = scripted_opener([http_error(429)])
    with pytest.raises(HttpError) as err:
        post_json("http://x", {}, retries=2, opener=opener, sleep=lambda s: None)
    assert err.value.status == 429 and calls["n"] == 3


def test_post_json_retries_network_problems():
    opener, calls = scripted_opener([urllib.error.URLError("no internet"), {"ok": 2}])
    assert post_json("http://x", {}, opener=opener, sleep=lambda s: None) == {"ok": 2}


# ================================================================ embeddings
def cosine(a, b):
    return sum(x * y for x, y in zip(a, b)) / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def test_fake_embedder_is_deterministic_normalised_and_meaningful():
    e = FakeEmbedder()
    v1, v2, v3 = e.embed(["maximum retail price", "price above the maximum retail price", "inspector enters the shop"])
    assert e.embed(["maximum retail price"])[0] == v1
    assert abs(math.sqrt(sum(x * x for x in v1)) - 1) < 1e-3 and len(v1) == 256
    assert cosine(v1, v2) > cosine(v1, v3)


class CountingEmbedder(FakeEmbedder):
    def __init__(self, fail_on_call=None):
        self.calls, self.fail_on_call = [], fail_on_call

    def embed(self, texts):
        self.calls.append(list(texts))
        if self.fail_on_call and len(self.calls) == self.fail_on_call:
            raise EmbeddingError("simulated rate limit")
        return super().embed(texts)


def test_embed_all_batches_keeps_order_and_pauses_between_batches(tmp_path):
    texts = [f"text number {i}" for i in range(45)]
    emb, cache, pauses = CountingEmbedder(), EmbeddingCache(tmp_path / "c.json"), []
    out = embed_all(emb, texts, cache, batch_size=20, pause=0.5, sleep=pauses.append)
    assert [len(c) for c in emb.calls] == [20, 20, 5] and pauses == [0.5, 0.5]
    assert out == FakeEmbedder().embed(texts)


def test_embed_all_uses_the_cache_so_a_rerun_costs_nothing(tmp_path):
    texts = ["alpha", "beta", "gamma"]
    path = tmp_path / "c.json"
    first = CountingEmbedder()
    embed_all(first, texts, EmbeddingCache(path), pause=0)
    second = CountingEmbedder()
    out = embed_all(second, texts + ["delta"], EmbeddingCache(path), pause=0)  # reloaded from the file
    assert second.calls == [["delta"]] and len(out) == 4
    assert not list(tmp_path.glob("*.tmp"))  # saved atomically, nothing left over


def test_a_stopped_run_keeps_its_progress_and_resumes(tmp_path):
    texts = [f"t{i}" for i in range(6)]
    path = tmp_path / "c.json"
    with pytest.raises(EmbeddingError):
        embed_all(CountingEmbedder(fail_on_call=2), texts, EmbeddingCache(path), batch_size=2, pause=0)
    resumed = CountingEmbedder()
    embed_all(resumed, texts, EmbeddingCache(path), batch_size=2, pause=0)
    assert resumed.calls == [["t2", "t3"], ["t4", "t5"]]  # the first batch was kept


def test_cache_is_keyed_by_model_and_survives_damage(tmp_path):
    path = tmp_path / "c.json"
    c = EmbeddingCache(path)
    c.put("model-a", "x", [1.0])
    c.save()
    assert EmbeddingCache(path).get("model-a", "x") == [1.0] and EmbeddingCache(path).get("model-b", "x") is None
    path.write_text("{ this is not json", encoding="utf-8")
    assert EmbeddingCache(path).get("model-a", "x") is None  # a damaged cache is only a miss


def test_embedding_text_has_act_number_heading_and_is_cut_when_huge():
    t = embedding_text("Example Act", "3A", "Penalty", "Whoever sells")
    assert t == "Example Act, section 3A: Penalty\nWhoever sells"
    assert len(embedding_text("A", "1", "H", "x" * 100_000)) <= 6000


def test_gemini_embedder_needs_settings(monkeypatch):
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(EmbeddingError, match="EMBEDDING_MODEL"):
        GeminiEmbedder()
    with pytest.raises(EmbeddingError, match="GEMINI_API_KEY"):
        GeminiEmbedder(model="some-model")
    with pytest.raises(EmbeddingError, match="Unknown EMBEDDING_PROVIDER"):
        get_embedder("nonsense")


def test_gemini_embedder_builds_the_request_and_reads_the_answer():
    seen = {}

    def fake_post(url, payload, headers):
        seen.update(url=url, payload=payload, headers=headers)
        return {"embeddings": [{"values": [0.1, 0.2]} for _ in payload["requests"]]}

    e = GeminiEmbedder(model="my-model", api_key="KEY", post=fake_post)
    assert e.embed(["a", "b"]) == [[0.1, 0.2], [0.1, 0.2]]
    assert seen["url"].endswith("/models/my-model:batchEmbedContents") and seen["headers"] == {"x-goog-api-key": "KEY"}
    assert seen["payload"]["requests"][0]["content"]["parts"][0]["text"] == "a"
    assert GeminiEmbedder(model="models/already", api_key="K", post=fake_post).model == "models/already"


def test_gemini_embedder_reports_wrong_answers_clearly():
    wrong_count = GeminiEmbedder(model="m", api_key="k", post=lambda *a: {"embeddings": [{"values": [1]}]})
    with pytest.raises(EmbeddingError, match="unexpected shape"):
        wrong_count.embed(["a", "b"])

    def refuse(*a):
        raise HttpError(403, "bad key")

    with pytest.raises(EmbeddingError, match="403"):
        GeminiEmbedder(model="m", api_key="k", post=refuse).embed(["a"])


# ================================================================ LLM fallback
def broken_act():
    """Section 4's heading is damaged so the regular expressions cannot find it; its text is still in the document."""
    return SAMPLE_ACT.replace(
        "4. Powers of inspectors.—An inspector may enter any shop during working hours.",
        "4 Powers of inspectors\nAn inspector may enter any shop\nduring working hours.",
    )


class FakeClient:
    def __init__(self, answers):
        self.answers, self.prompts = list(answers), []

    def complete_json(self, prompt):
        self.prompts.append(prompt)
        a = self.answers.pop(0)
        return a if isinstance(a, str) else json.dumps(a)


def test_a_verbatim_answer_is_accepted_and_marked_for_review():
    result = sectionize_text(broken_act())
    assert result.missing == ["4"]
    client = FakeClient([{"section_no": "4", "heading": "Powers of inspectors",
                          "text": "An inspector may enter any shop during working hours."}])  # spacing differs: fine
    outcome = recover_sections(result, client)
    assert outcome.recovered == ["4"] and not outcome.rejected and result.missing == []
    rec = next(s for s in result.sections if s.section_no == "4")
    assert rec.source_method == "llm" and rec.needs_review
    assert rec.heading == "Powers of inspectors"  # the heading comes from the official index, not from the model
    assert [s.section_no for s in result.top_level] == ["1", "2", "3", "3A", "4", "5", "Schedule-1"]  # index order
    assert "Powers of inspectors" in client.prompts[0] and "--- DOCUMENT START ---" in client.prompts[0]


def test_invented_text_is_rejected():
    result = sectionize_text(broken_act())
    outcome = recover_sections(result, FakeClient([{"text": "An inspector may enter any home at any hour."}]))
    assert outcome.recovered == [] and "word for word" in outcome.rejected["4"]
    assert result.missing == ["4"] and "4" not in [s.section_no for s in result.sections]


@pytest.mark.parametrize(
    "answer, reason",
    [
        ({"found": False}, "not in the document"),
        ("this is not json", "valid JSON"),
        ({"text": "short"}, "too short"),
        ({"text": ""}, "too short"),
    ],
)
def test_other_bad_answers_are_rejected(answer, reason):
    result = sectionize_text(broken_act())
    outcome = recover_sections(result, FakeClient([answer]))
    assert not outcome.recovered and reason in outcome.rejected["4"]


def test_an_answer_that_is_most_of_the_document_is_rejected():
    result = sectionize_text(broken_act())
    outcome = recover_sections(result, FakeClient([{"text": result.body}]))
    assert "too long" in outcome.rejected["4"]


def test_nothing_is_sent_when_nothing_is_missing_or_there_is_no_index():
    clean = sectionize_text(SAMPLE_ACT)
    client = FakeClient([])
    assert recover_sections(clean, client).recovered == [] and client.prompts == []


def test_a_huge_document_is_refused_and_calls_are_capped():
    result = sectionize_text(broken_act())
    with pytest.raises(LlmError, match="over the limit"):
        recover_sections(result, FakeClient([]), max_body_chars=50)
    capped = sectionize_text(broken_act())
    client = FakeClient([{"found": False}])
    recover_sections(capped, client, max_calls=0)
    assert client.prompts == []


def test_recovered_definitions_are_split_into_rows():
    text = SAMPLE_ACT.replace("2. Definitions.—(1) In this Act, unless", "2 Definitions\n(1) In this Act, unless")
    result = sectionize_text(text)
    assert "2" in result.missing
    body_defs = "(1) “package” means a wrapped item offered for sale;\n(2) “maximum retail price” means the highest price, inclusive of all taxes, that\nmay be printed on a package;\n(3) “trader” means any person who sells packages."
    outcome = recover_sections(result, FakeClient([{"text": body_defs}]))
    nos = [s.section_no for s in result.sections]
    assert outcome.recovered == ["2"] and nos[:2] == ["1", "2"] and {"2(1)", "2(2)", "2(3)"} <= set(nos)
    assert all(s.source_method == "llm" and s.needs_review for s in result.sections if s.section_no.startswith("2"))


def test_gemini_client_needs_settings_and_reads_the_answer(monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(LlmError, match="LLM_MODEL"):
        GeminiClient()
    with pytest.raises(LlmError, match="GEMINI_API_KEY"):
        GeminiClient(model="m")
    seen = {}

    def fake_post(url, payload, headers):
        seen.update(url=url, payload=payload)
        return {"candidates": [{"content": {"parts": [{"text": '{"text": "x"}'}]}}]}

    client = GeminiClient(model="m", api_key="k", post=fake_post)
    assert client.complete_json("hello") == '{"text": "x"}'
    assert seen["url"].endswith("/models/m:generateContent")
    assert seen["payload"]["generationConfig"]["temperature"] == 0
    bad = GeminiClient(model="m", api_key="k", post=lambda *a: {"unexpected": 1})
    with pytest.raises(LlmError, match="unexpected shape"):
        bad.complete_json("hello")
