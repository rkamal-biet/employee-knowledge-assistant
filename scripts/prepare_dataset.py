"""Build data/sample_data.json from raw source files in raw_data/.

Simulates a real-world data-prep step: structured records come from an Excel
roster, documents come from markdown files (with YAML-style front matter) and
PDFs. Run whenever the raw files change:

    pip install openpyxl pypdf     # data-prep only deps
    python -m scripts.prepare_dataset
"""
import json
import re
from pathlib import Path

from openpyxl import load_workbook
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "raw_data"
DOCS = RAW / "documents"
OUT = ROOT / "data" / "sample_data.json"

# Metadata for PDFs (no front matter inside a PDF, so it lives here —
# in real systems this often comes from a DMS or a manually curated manifest).
PDF_META = {
    "leave_policy.pdf": {
        "title": "Employee Handbook - Leave Policy",
        "doc_type": "policy",
        "related_entity": "Human Resources",
    },
    "onboarding_guide.pdf": {
        "title": "Onboarding Guide for New Engineers",
        "doc_type": "policy",
        "related_entity": "Engineering",
    },
}


def norm(text: str) -> str:
    """Collapse all whitespace to single spaces (PDF extraction adds line breaks)."""
    return " ".join(text.split())


def split_list(cell) -> list[str]:
    return [s.strip() for s in str(cell or "").split(",") if s.strip()]


# ---------- 1. Structured records from the Excel roster ----------
def read_roster() -> tuple[list, list, list]:
    wb = load_workbook(RAW / "employee_roster.xlsx", read_only=True)

    def rows(sheet_name: str) -> list[dict]:
        ws = wb[sheet_name]
        it = ws.iter_rows(values_only=True)
        headers = [str(h) for h in next(it)]
        return [dict(zip(headers, r)) for r in it if any(v is not None for v in r)]

    departments = [
        {"name": r["name"], "description": r.get("description") or ""}
        for r in rows("Departments")
    ]
    projects = [
        {"name": r["name"], "description": r.get("description") or "",
         "department": r.get("department") or "", "status": r.get("status") or "active"}
        for r in rows("Projects")
    ]
    employees = [
        {"name": r["name"], "email": r["email"], "role": r.get("role") or "",
         "department": r.get("department") or "",
         "manager_email": r.get("manager_email") or "",
         "skills": split_list(r.get("skills")),
         "projects": split_list(r.get("projects"))}
        for r in rows("Employees")
    ]
    return departments, projects, employees


# ---------- 2. Documents from markdown (front matter) ----------
FRONT_MATTER = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)


def read_markdown(path: Path) -> dict:
    m = FRONT_MATTER.match(path.read_text(encoding="utf-8"))
    if not m:
        raise ValueError(f"{path.name}: missing front matter block")
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return {
        "title": meta.get("title", path.stem),
        "doc_type": meta.get("doc_type", "general"),
        "related_entity": meta.get("related_entity", ""),
        "content": norm(m.group(2)),
    }


# ---------- 3. Documents from PDFs ----------
def read_pdf(path: Path) -> dict:
    meta = PDF_META.get(path.name, {})
    reader = PdfReader(str(path))
    text = " ".join(page.extract_text() or "" for page in reader.pages)
    title = meta.get("title", path.stem)
    text = norm(text)
    # Strip the title heading if the PDF body starts with it
    if text.startswith(title):
        text = text[len(title):].strip()
    return {
        "title": title,
        "doc_type": meta.get("doc_type", "general"),
        "related_entity": meta.get("related_entity", ""),
        "content": text,
    }


def main() -> None:
    departments, projects, employees = read_roster()
    print(f"Roster: {len(employees)} employees, {len(departments)} departments, "
          f"{len(projects)} projects")

    documents = []
    for path in sorted(DOCS.iterdir()):
        if path.suffix == ".md":
            doc = read_markdown(path)
        elif path.suffix == ".pdf":
            doc = read_pdf(path)
        else:
            print(f"  skipping {path.name} (unsupported type)")
            continue
        print(f"  parsed {path.name} -> '{doc['title']}' ({len(doc['content'])} chars)")
        documents.append(doc)

    dataset = {
        "departments": departments,
        "projects": projects,
        "employees": employees,
        "documents": documents,
    }
    OUT.write_text(json.dumps(dataset, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nWrote {OUT.relative_to(ROOT)} "
          f"({len(documents)} documents, {sum(len(d['content']) for d in documents)} chars total)")


if __name__ == "__main__":
    main()
