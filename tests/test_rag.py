import json

import pytest

import llm
import main
import rag


def test_real_faiss_index_uses_normalized_embeddings_and_e5_prefixes():
    inputs = []

    def encode(texts):
        inputs.extend(texts)
        return [[3, 0] if "loyer" in text else [0, 9] for text in texts]

    documents = [
        {"doc_id": "fixed", "title": "Le loyer", "text": "Le loyer est fixe.", "provenance": "Test"},
        {"doc_id": "variable", "title": "Les courses", "text": "Les courses varient.", "provenance": "Test"},
    ]
    index = rag.DenseIndex(documents, encode)
    result = index.retrieve("Comment classer le loyer ?", k=1)

    assert inputs[0].startswith("passage: Le loyer")
    assert inputs[-1] == "query: Comment classer le loyer ?"
    assert [item["doc_id"] for item in result["before_rerank"]] == ["fixed", "variable"]
    assert result["before_rerank"] == result["after_rerank"]
    passage, = result["passages"]
    assert passage["chunk_id"] == "fixed:1" and passage["score"] == pytest.approx(1.0)
    assert index.retrieve(" ") == {"passages": [], "before_rerank": [], "after_rerank": []}
    with pytest.raises(ValueError, match="Aucun reranker"):
        index.retrieve("loyer", rerank=True)


def test_rerank_preserves_dense_candidates_and_uses_cross_encoder_order():
    documents = [
        {"doc_id": f"doc-{i}", "title": str(i), "text": f"Passage {i}.", "provenance": "Test"}
        for i in range(15)
    ]

    def encode(texts):
        return [[1.0, float(i + 1)] for i, _ in enumerate(texts)]

    pairs_seen = []

    def score(pairs):
        pairs_seen.extend(pairs)
        return list(range(len(pairs)))

    index = rag.DenseIndex(documents, encode, score)
    baseline = index.retrieve("question")
    reranked = index.retrieve("question", rerank=True)
    assert baseline["before_rerank"] == reranked["before_rerank"]
    assert len(pairs_seen) == 12 and len(reranked["passages"]) == 5
    assert [item["chunk_id"] for item in reranked["after_rerank"]] == [
        item["chunk_id"] for item in reversed(baseline["before_rerank"])
    ]


def test_corpus_has_15_original_fiches_and_stable_unique_chunks():
    documents = rag.load_corpus()
    assert len(documents) == 15
    assert all(150 <= len(document["text"].split()) <= 350 for document in documents)
    chunks = rag.DenseIndex(documents, lambda texts: [[1.0, 0.0] for _ in texts]).chunks
    assert len({chunk["chunk_id"] for chunk in chunks}) == len(chunks) == 15
    assert all(chunk["chunk_id"] == f"{chunk['doc_id']}:1" for chunk in chunks)


@pytest.mark.parametrize("question,reply_status,chunk_ids,expected_status", [
    ("Qu’est-ce qu’une charge fixe ?", "answered", ["fixture-1", "fixture-1"], "answered"),
    ("Quel est mon numéro de compte ?", "abstained", [], "abstained"),
    ("Qu’est-ce qu’une charge fixe ?", "answered", ["fixture-1", "invente"], "abstained"),
    ("Quel est mon numéro de compte ?", "answered", [], "abstained"),
])
def test_level_one_cites_only_available_evidence_or_abstains(
    question, reply_status, chunk_ids, expected_status, contract_context, mock_retrieve, monkeypatch,
):
    monkeypatch.setattr(rag, "retrieve", mock_retrieve)

    def generate(messages):
        payload = json.loads(messages[-1]["content"])
        assert payload["question"] == question
        assert payload["passages"][0]["chunk_id"] == "fixture-1"
        assert "D01" not in messages[-1]["content"]
        return {"text": json.dumps({"answer": "Une charge fixe est récurrente.", "status": reply_status,
                                    "citations": chunk_ids}), "tokens": {"input": 23, "output": 42},
                "tool_calls": [], "finish_reason": "stop"}

    monkeypatch.setattr(llm, "generate", generate)
    result = main.run(1, question, [], contract_context)
    assert result["status"] == expected_status
    assert [step["kind"] for step in result["trace"]["steps"]] == ["retrieval", "llm"]
    assert result["citations"] == ([{"doc_id": "fixture-doc", "chunk_id": "fixture-1"}]
                                    if expected_status == "answered" else [])
    if expected_status == "abstained":
        assert "Je ne dispose pas" in result["answer"]


def test_no_passages_abstains_without_calling_the_model(monkeypatch, contract_context):
    monkeypatch.setattr(rag, "retrieve", lambda query: {"passages": [], "before_rerank": [], "after_rerank": []})
    monkeypatch.setattr(llm, "generate", lambda messages: pytest.fail("appel inattendu"))
    result = main.run(1, "Quel jour paie mon employeur ?", [], contract_context)
    assert result["status"] == "abstained"
    assert result["tokens"] == {"input": 0, "output": 0}
