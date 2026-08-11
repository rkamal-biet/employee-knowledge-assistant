"""Graph RAG pipeline: vector search (pgvector) + graph facts (Neo4j) -> gpt-4o-mini."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app import graph
from backend.app.config import get_settings
from backend.app.models import Chunk, Document
from backend.app.services.embeddings import embed_text, get_client

settings = get_settings()


def vector_search(db: Session, query: str, top_k: int = 5) -> list[dict]:
    """Cosine-similarity search over chunk embeddings."""
    query_emb = embed_text(query)
    stmt = (
        select(
            Chunk.id,
            Chunk.document_id,
            Chunk.text,
            Document.title,
            Chunk.embedding.cosine_distance(query_emb).label("distance"),
        )
        .join(Document, Chunk.document_id == Document.id)
        .order_by("distance")
        .limit(top_k)
    )
    rows = db.execute(stmt).all()
    return [
        {
            "chunk_id": r.id,
            "document_id": r.document_id,
            "document_title": r.title,
            "text": r.text,
            "score": round(1.0 - float(r.distance), 4),  # cosine similarity
        }
        for r in rows
    ]


def extract_entities(question: str) -> list[str]:
    """Match known graph entity names mentioned in the question."""
    q_lower = question.lower()
    found = []
    for name in graph.all_entity_names():
        if name and name.lower() in q_lower:
            found.append(name)
    # Also match individual capitalized words against entity names (partial)
    return sorted(set(found), key=len, reverse=True)[:8]


def answer_question(db: Session, question: str, top_k: int = 5) -> dict:
    # 1. Vector retrieval
    sources = vector_search(db, question, top_k)

    # 2. Graph retrieval
    entities = extract_entities(question)
    facts = graph.facts_for_entities(entities)

    # 3. Build prompt
    doc_context = "\n\n".join(
        f"[Source {i+1}: {s['document_title']}]\n{s['text']}" for i, s in enumerate(sources)
    ) or "No relevant documents found."
    graph_context = "\n".join(
        f"({f['source']}) -[{f['relationship']}]-> ({f['target']})" for f in facts
    ) or "No relevant graph relationships found."

    system_prompt = (
        "You are an internal Employee Knowledge Assistant. Answer questions about "
        "employees, teams, projects, skills, and reporting relationships using ONLY "
        "the provided document context and knowledge-graph facts. Graph facts are "
        "authoritative for relationships (who reports to whom, skills, project "
        "membership). If the answer is not in the context, say you don't have that "
        "information. Be concise and cite which sources or facts you used."
    )
    user_prompt = (
        f"DOCUMENT CONTEXT:\n{doc_context}\n\n"
        f"KNOWLEDGE GRAPH FACTS:\n{graph_context}\n\n"
        f"QUESTION: {question}"
    )

    resp = get_client().chat.completions.create(
        model=settings.chat_model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.1,
        max_tokens=600,
    )
    answer = resp.choices[0].message.content

    return {
        "question": question,
        "answer": answer,
        "sources": sources,
        "graph_facts": facts,
        "graph_entities": entities,
    }
