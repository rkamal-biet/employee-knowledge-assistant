"""Neo4j client — stores entities and relationships for Graph RAG."""
from neo4j import GraphDatabase

from backend.app.config import get_settings

settings = get_settings()

_driver = None


def get_driver():
    global _driver
    if _driver is None:
        _driver = GraphDatabase.driver(
            settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password)
        )
    return _driver


def close_driver():
    global _driver
    if _driver is not None:
        _driver.close()
        _driver = None


# ---------- Write operations ----------

def upsert_department(name: str, description: str = "") -> None:
    with get_driver().session() as s:
        s.run(
            "MERGE (d:Department {name: $name}) SET d.description = $description",
            name=name, description=description,
        )


def upsert_project(name: str, description: str = "", department: str = "", status: str = "active") -> None:
    with get_driver().session() as s:
        s.run(
            "MERGE (p:Project {name: $name}) SET p.description = $description, p.status = $status",
            name=name, description=description, status=status,
        )
        if department:
            s.run(
                """
                MERGE (d:Department {name: $department})
                WITH d MATCH (p:Project {name: $name})
                MERGE (p)-[:BELONGS_TO]->(d)
                """,
                name=name, department=department,
            )


def upsert_employee(
    name: str,
    email: str,
    role: str = "",
    department: str = "",
    manager_name: str = "",
    skills: list[str] | None = None,
    projects: list[str] | None = None,
) -> None:
    with get_driver().session() as s:
        s.run(
            "MERGE (e:Employee {email: $email}) SET e.name = $name, e.role = $role",
            email=email, name=name, role=role,
        )
        if department:
            s.run(
                """
                MERGE (d:Department {name: $department})
                WITH d MATCH (e:Employee {email: $email})
                MERGE (e)-[:WORKS_IN]->(d)
                """,
                email=email, department=department,
            )
        if manager_name:
            s.run(
                """
                MATCH (e:Employee {email: $email})
                MERGE (m:Employee {name: $manager_name})
                MERGE (e)-[:REPORTS_TO]->(m)
                """,
                email=email, manager_name=manager_name,
            )
        for skill in skills or []:
            s.run(
                """
                MATCH (e:Employee {email: $email})
                MERGE (sk:Skill {name: $skill})
                MERGE (e)-[:HAS_SKILL]->(sk)
                """,
                email=email, skill=skill.strip(),
            )
        for project in projects or []:
            s.run(
                """
                MATCH (e:Employee {email: $email})
                MERGE (p:Project {name: $project})
                MERGE (e)-[:WORKS_ON]->(p)
                """,
                email=email, project=project.strip(),
            )


# ---------- Read operations ----------

def employee_relationships(name: str) -> list[dict]:
    """All direct relationships of an employee (matched by name, case-insensitive)."""
    query = """
    MATCH (e:Employee) WHERE toLower(e.name) CONTAINS toLower($name)
    MATCH (e)-[r]->(t)
    RETURN e.name AS source, type(r) AS relationship, coalesce(t.name, '') AS target
    UNION
    MATCH (e:Employee) WHERE toLower(e.name) CONTAINS toLower($name)
    MATCH (s)-[r]->(e)
    RETURN coalesce(s.name, '') AS source, type(r) AS relationship, e.name AS target
    """
    with get_driver().session() as s:
        return [dict(rec) for rec in s.run(query, name=name)]


def facts_for_entities(entities: list[str], limit: int = 40) -> list[dict]:
    """Fetch graph triples touching any of the given entity names."""
    if not entities:
        return []
    query = """
    UNWIND $entities AS ent
    MATCH (n) WHERE toLower(n.name) CONTAINS toLower(ent)
    MATCH (n)-[r]-(m)
    WITH DISTINCT n, r, m
    RETURN
      CASE WHEN startNode(r) = n THEN n.name ELSE m.name END AS source,
      type(r) AS relationship,
      CASE WHEN startNode(r) = n THEN m.name ELSE n.name END AS target
    LIMIT $limit
    """
    with get_driver().session() as s:
        return [dict(rec) for rec in s.run(query, entities=entities, limit=limit)]


def all_entity_names() -> list[str]:
    with get_driver().session() as s:
        recs = s.run("MATCH (n) WHERE n.name IS NOT NULL RETURN DISTINCT n.name AS name")
        return [r["name"] for r in recs]


def graph_stats() -> dict:
    with get_driver().session() as s:
        nodes = s.run("MATCH (n) RETURN count(n) AS c").single()["c"]
        rels = s.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
    return {"nodes": nodes, "relationships": rels}
