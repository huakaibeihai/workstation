from sqlalchemy.dialects import postgresql

from backend.app.services.rag_retrieval import (
    RetrievedSource,
    build_postgresql_retrieval_statement,
    build_rag_prompt,
)


def test_postgresql_retrieval_uses_cosine_distance_and_limit():
    statement = build_postgresql_retrieval_statement(
        user_id=7,
        query_vector=[1.0] + [0.0] * 767,
        model="test-model",
        dimensions=768,
        top_k=3,
    )

    sql = str(statement.compile(dialect=postgresql.dialect()))

    assert "<=>" in sql
    assert "stored_files.user_id" in sql
    assert "chunk_embeddings.model" in sql
    assert "chunk_embeddings.dimensions" in sql
    assert statement._limit_clause.value == 3


def test_build_rag_prompt_numbers_sources():
    prompt = build_rag_prompt(
        "What is the policy?",
        [
            RetrievedSource(
                file_id=1,
                filename="policy.txt",
                chunk_id=2,
                chunk_index=0,
                content="The policy is documented here.",
                score=1.0,
            )
        ],
    )

    assert "Question:\nWhat is the policy?" in prompt
    assert "[1] File: policy.txt; chunk_index: 0" in prompt
    assert "Cite supporting sources with [1], [2]" in prompt
