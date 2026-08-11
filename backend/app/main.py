"""Employee Knowledge Assistant — FastAPI backend (Graph RAG)."""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app import graph
from backend.app.database import get_db, init_db
from backend.app.models import (
    ApiLog,
    Chunk,
    Department,
    Document,
    Employee,
    Project,
    QuestionLog,
)
from backend.app.schemas import (
    AskRequest,
    AskResponse,
    DepartmentCreate,
    DepartmentOut,
    DocumentCreate,
    DocumentOut,
    EmployeeCreate,
    EmployeeOut,
    ProjectCreate,
    ProjectOut,
    SearchRequest,
    SearchResponse,
)
from backend.app.security import require_api_key
from backend.app.services.embeddings import chunk_text, embed_texts
from backend.app.services.rag import answer_question, vector_search

limiter = Limiter(key_func=get_remote_address)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield
    graph.close_driver()


app = FastAPI(
    title="Employee Knowledge Assistant API",
    description="Graph RAG over employees, teams, projects and skills "
    "(FastAPI + Postgres/pgvector + Neo4j + OpenAI).",
    version="1.0.0",
    lifespan=lifespan,
)
app.state.limiter = limiter

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": "Rate limit exceeded. Please try again later."},
    )


@app.middleware("http")
async def log_requests(request: Request, call_next):
    response = await call_next(request)
    try:
        if request.url.path not in ("/health", "/docs", "/openapi.json"):
            from backend.app.database import SessionLocal

            db = SessionLocal()
            db.add(
                ApiLog(
                    method=request.method,
                    path=request.url.path,
                    status_code=response.status_code,
                )
            )
            db.commit()
            db.close()
    except Exception:
        pass  # never fail a request because logging failed
    return response


# ---------------- Health ----------------
@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "service": "employee-knowledge-assistant"}


# ---------------- Departments ----------------
@app.post("/departments", response_model=DepartmentOut, status_code=201, tags=["Departments"],
          dependencies=[Depends(require_api_key)])
def create_department(payload: DepartmentCreate, db: Session = Depends(get_db)):
    existing = db.scalar(select(Department).where(Department.name == payload.name))
    if existing:
        raise HTTPException(409, detail=f"Department '{payload.name}' already exists.")
    dept = Department(name=payload.name, description=payload.description)
    db.add(dept)
    db.commit()
    db.refresh(dept)
    graph.upsert_department(payload.name, payload.description)
    return dept


@app.get("/departments", response_model=list[DepartmentOut], tags=["Departments"],
         dependencies=[Depends(require_api_key)])
def list_departments(db: Session = Depends(get_db)):
    return db.scalars(select(Department)).all()


# ---------------- Employees ----------------
def _employee_out(e: Employee) -> EmployeeOut:
    return EmployeeOut(
        id=e.id,
        name=e.name,
        email=e.email,
        role=e.role,
        department=e.department.name if e.department else None,
        manager=e.manager.name if e.manager else None,
        skills=[s.strip() for s in e.skills.split(",") if s.strip()],
    )


@app.post("/employees", response_model=EmployeeOut, status_code=201, tags=["Employees"],
          dependencies=[Depends(require_api_key)])
def create_employee(payload: EmployeeCreate, db: Session = Depends(get_db)):
    if db.scalar(select(Employee).where(Employee.email == payload.email)):
        raise HTTPException(409, detail=f"Employee with email '{payload.email}' already exists.")

    dept = None
    if payload.department:
        dept = db.scalar(select(Department).where(Department.name == payload.department))
        if not dept:
            dept = Department(name=payload.department)
            db.add(dept)
            db.flush()
            graph.upsert_department(payload.department)

    manager = None
    if payload.manager_email:
        manager = db.scalar(select(Employee).where(Employee.email == payload.manager_email))

    emp = Employee(
        name=payload.name,
        email=payload.email,
        role=payload.role,
        department_id=dept.id if dept else None,
        manager_id=manager.id if manager else None,
        skills=", ".join(payload.skills),
    )
    db.add(emp)
    db.commit()
    db.refresh(emp)

    graph.upsert_employee(
        name=payload.name,
        email=payload.email,
        role=payload.role,
        department=payload.department,
        manager_name=manager.name if manager else "",
        skills=payload.skills,
        projects=payload.projects,
    )
    return _employee_out(emp)


@app.get("/employees", response_model=list[EmployeeOut], tags=["Employees"],
         dependencies=[Depends(require_api_key)])
def list_employees(db: Session = Depends(get_db)):
    return [_employee_out(e) for e in db.scalars(select(Employee)).all()]


@app.get("/employees/{employee_id}/relationships", tags=["Employees"],
         dependencies=[Depends(require_api_key)])
def employee_relationships(employee_id: int, db: Session = Depends(get_db)):
    emp = db.get(Employee, employee_id)
    if not emp:
        raise HTTPException(404, detail=f"Employee {employee_id} not found.")
    rels = graph.employee_relationships(emp.name)
    return {"employee": emp.name, "relationships": rels}


# ---------------- Projects ----------------
@app.post("/projects", response_model=ProjectOut, status_code=201, tags=["Projects"],
          dependencies=[Depends(require_api_key)])
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    if db.scalar(select(Project).where(Project.name == payload.name)):
        raise HTTPException(409, detail=f"Project '{payload.name}' already exists.")
    dept = None
    if payload.department:
        dept = db.scalar(select(Department).where(Department.name == payload.department))
    proj = Project(
        name=payload.name,
        description=payload.description,
        department_id=dept.id if dept else None,
        status=payload.status,
    )
    db.add(proj)
    db.commit()
    db.refresh(proj)
    graph.upsert_project(payload.name, payload.description, payload.department, payload.status)
    return proj


@app.get("/projects", response_model=list[ProjectOut], tags=["Projects"],
         dependencies=[Depends(require_api_key)])
def list_projects(db: Session = Depends(get_db)):
    return db.scalars(select(Project)).all()


# ---------------- Documents ----------------
@app.post("/documents", response_model=DocumentOut, status_code=201, tags=["Documents"],
          dependencies=[Depends(require_api_key)])
@limiter.limit("20/minute")
def create_document(request: Request, payload: DocumentCreate, db: Session = Depends(get_db)):
    doc = Document(
        title=payload.title,
        doc_type=payload.doc_type,
        related_entity=payload.related_entity,
        content=payload.content,
    )
    db.add(doc)
    db.flush()

    pieces = chunk_text(payload.content)
    embeddings = embed_texts(pieces)
    for i, (piece, emb) in enumerate(zip(pieces, embeddings)):
        db.add(Chunk(document_id=doc.id, chunk_index=i, text=piece, embedding=emb))
    db.commit()
    db.refresh(doc)
    return doc


@app.get("/documents", response_model=list[DocumentOut], tags=["Documents"],
         dependencies=[Depends(require_api_key)])
def list_documents(db: Session = Depends(get_db)):
    return db.scalars(select(Document)).all()


# ---------------- Search ----------------
@app.post("/search", response_model=SearchResponse, tags=["RAG"],
          dependencies=[Depends(require_api_key)])
@limiter.limit("10/minute")
def search(request: Request, payload: SearchRequest, db: Session = Depends(get_db)):
    results = vector_search(db, payload.query, payload.top_k)
    return {"query": payload.query, "results": results}


# ---------------- Ask (Graph RAG) ----------------
@app.post("/ask", response_model=AskResponse, tags=["RAG"],
          dependencies=[Depends(require_api_key)])
@limiter.limit("5/minute")
def ask(request: Request, payload: AskRequest, db: Session = Depends(get_db)):
    try:
        result = answer_question(db, payload.question, payload.top_k)
    except Exception as exc:
        raise HTTPException(500, detail=f"RAG pipeline error: {exc}") from exc

    top_score = result["sources"][0]["score"] if result["sources"] else 0.0
    db.add(QuestionLog(question=payload.question, answer=result["answer"], top_score=top_score))
    db.commit()
    return result


# ---------------- Stats ----------------
@app.get("/stats", tags=["Health"], dependencies=[Depends(require_api_key)])
def stats(db: Session = Depends(get_db)):
    return {
        "employees": len(db.scalars(select(Employee)).all()),
        "departments": len(db.scalars(select(Department)).all()),
        "projects": len(db.scalars(select(Project)).all()),
        "documents": len(db.scalars(select(Document)).all()),
        "chunks": len(db.scalars(select(Chunk)).all()),
        "graph": graph.graph_stats(),
    }
