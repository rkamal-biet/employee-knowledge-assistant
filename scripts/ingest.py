"""Ingest sample data into Postgres (structured + pgvector) and Neo4j (graph).

Usage (from project root, with .env configured):
    python -m scripts.ingest                 # local
    docker compose exec backend python -m scripts.ingest   # inside docker
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from backend.app import graph  # noqa: E402
from backend.app.database import SessionLocal, init_db  # noqa: E402
from backend.app.models import Chunk, Department, Document, Employee, Project  # noqa: E402
from backend.app.services.embeddings import chunk_text, embed_texts  # noqa: E402

DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "sample_data.json"


def main() -> None:
    print("Initialising Postgres schema (pgvector + tables)...")
    init_db()

    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    db = SessionLocal()

    try:
        # ---- Departments ----
        print(f"Ingesting {len(data['departments'])} departments...")
        for d in data["departments"]:
            if not db.scalar(select(Department).where(Department.name == d["name"])):
                db.add(Department(name=d["name"], description=d.get("description", "")))
            graph.upsert_department(d["name"], d.get("description", ""))
        db.commit()

        dept_by_name = {d.name: d for d in db.scalars(select(Department)).all()}

        # ---- Projects ----
        print(f"Ingesting {len(data['projects'])} projects...")
        for p in data["projects"]:
            if not db.scalar(select(Project).where(Project.name == p["name"])):
                dept = dept_by_name.get(p.get("department", ""))
                db.add(Project(
                    name=p["name"],
                    description=p.get("description", ""),
                    department_id=dept.id if dept else None,
                    status=p.get("status", "active"),
                ))
            graph.upsert_project(p["name"], p.get("description", ""),
                                 p.get("department", ""), p.get("status", "active"))
        db.commit()

        # ---- Employees (two passes: create, then wire managers) ----
        print(f"Ingesting {len(data['employees'])} employees...")
        for e in data["employees"]:
            if not db.scalar(select(Employee).where(Employee.email == e["email"])):
                dept = dept_by_name.get(e.get("department", ""))
                db.add(Employee(
                    name=e["name"],
                    email=e["email"],
                    role=e.get("role", ""),
                    department_id=dept.id if dept else None,
                    skills=", ".join(e.get("skills", [])),
                ))
        db.commit()

        emp_by_email = {e.email: e for e in db.scalars(select(Employee)).all()}
        for e in data["employees"]:
            mgr_email = e.get("manager_email", "")
            if mgr_email and mgr_email in emp_by_email:
                emp_by_email[e["email"]].manager_id = emp_by_email[mgr_email].id
        db.commit()

        for e in data["employees"]:
            mgr = emp_by_email.get(e.get("manager_email", ""))
            graph.upsert_employee(
                name=e["name"],
                email=e["email"],
                role=e.get("role", ""),
                department=e.get("department", ""),
                manager_name=mgr.name if mgr else "",
                skills=e.get("skills", []),
                projects=e.get("projects", []),
            )

        # ---- Documents + chunks + embeddings ----
        print(f"Ingesting {len(data['documents'])} documents (chunk + embed)...")
        for d in data["documents"]:
            if db.scalar(select(Document).where(Document.title == d["title"])):
                print(f"  - '{d['title']}' already exists, skipping")
                continue
            doc = Document(
                title=d["title"],
                doc_type=d.get("doc_type", "general"),
                related_entity=d.get("related_entity", ""),
                content=d["content"],
            )
            db.add(doc)
            db.flush()
            pieces = chunk_text(d["content"])
            embeddings = embed_texts(pieces)
            for i, (piece, emb) in enumerate(zip(pieces, embeddings)):
                db.add(Chunk(document_id=doc.id, chunk_index=i, text=piece, embedding=emb))
            print(f"  - '{d['title']}': {len(pieces)} chunk(s) embedded")
        db.commit()

        stats = graph.graph_stats()
        print("\nDone.")
        print(f"  Postgres: {len(emp_by_email)} employees, "
              f"{len(dept_by_name)} departments, "
              f"{len(db.scalars(select(Document)).all())} documents, "
              f"{len(db.scalars(select(Chunk)).all())} chunks")
        print(f"  Neo4j:    {stats['nodes']} nodes, {stats['relationships']} relationships")
    finally:
        db.close()
        graph.close_driver()


if __name__ == "__main__":
    main()
