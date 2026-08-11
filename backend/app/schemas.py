from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


# ---------- Departments ----------
class DepartmentCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = ""


class DepartmentOut(DepartmentCreate):
    id: int

    model_config = {"from_attributes": True}


# ---------- Employees ----------
class EmployeeCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: EmailStr
    role: str = ""
    department: str = ""
    manager_email: str = ""
    skills: list[str] = []
    projects: list[str] = []


class EmployeeOut(BaseModel):
    id: int
    name: str
    email: str
    role: str
    department: str | None = None
    manager: str | None = None
    skills: list[str] = []

    model_config = {"from_attributes": True}


# ---------- Projects ----------
class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = ""
    department: str = ""
    status: str = "active"


class ProjectOut(BaseModel):
    id: int
    name: str
    description: str
    status: str

    model_config = {"from_attributes": True}


# ---------- Documents ----------
class DocumentCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    doc_type: str = "general"
    related_entity: str = ""
    content: str = Field(..., min_length=1)


class DocumentOut(BaseModel):
    id: int
    title: str
    doc_type: str
    related_entity: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------- Search ----------
class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int = Field(5, ge=1, le=20)


class SearchResult(BaseModel):
    chunk_id: int
    document_id: int
    document_title: str
    text: str
    score: float


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]


# ---------- Ask (Graph RAG) ----------
class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    top_k: int = Field(5, ge=1, le=10)


class GraphFact(BaseModel):
    source: str
    relationship: str
    target: str


class AskResponse(BaseModel):
    question: str
    answer: str
    sources: list[SearchResult]
    graph_facts: list[GraphFact]
    graph_entities: list[str]
