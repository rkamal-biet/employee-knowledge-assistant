---
title: Project Alpha - Technical Overview
doc_type: project
related_entity: Project Alpha
---

Project Alpha is the company's internal Employee Knowledge Assistant. It is built with FastAPI as the backend framework, Neo4j as the graph database for storing entities and relationships, and PostgreSQL with the pgvector extension as the vector store for document embeddings. The system uses OpenAI's gpt-4o-mini for answer generation and text-embedding-3-small for creating 1536-dimensional embeddings.

Sneha Iyer is the technical lead for Project Alpha and designed the Graph RAG pipeline. Ananya Rao built the Neo4j integration layer and the relationship query APIs. The project is sponsored by the Data Science department under Priya Nair.

Key milestones: MVP completed in June 2026, production rollout planned for September 2026. The retrieval flow combines cosine-similarity vector search over document chunks with Cypher-based graph traversal, then feeds both contexts to the LLM.
