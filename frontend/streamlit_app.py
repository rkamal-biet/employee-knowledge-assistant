"""Employee Knowledge Assistant — Streamlit frontend."""
import os

import pandas as pd
import requests
import streamlit as st

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
DEFAULT_API_KEY = os.getenv("API_KEY", "change-me-super-secret-key")

st.set_page_config(page_title="Employee Knowledge Assistant", page_icon="🧠", layout="wide")

# ---------- Sidebar ----------
with st.sidebar:
    st.title("🧠 EKA")
    st.caption("Employee Knowledge Assistant\n\nFastAPI · Neo4j · pgvector · OpenAI")
    api_key = st.text_input("API Key", value=DEFAULT_API_KEY, type="password")
    st.divider()
    try:
        r = requests.get(f"{BACKEND_URL}/health", timeout=5)
        if r.ok:
            st.success("Backend: online")
        else:
            st.error(f"Backend: {r.status_code}")
    except Exception:
        st.error("Backend: unreachable")

HEADERS = {"X-API-Key": api_key}


def api(method: str, path: str, **kwargs):
    try:
        r = requests.request(method, f"{BACKEND_URL}{path}", headers=HEADERS, timeout=60, **kwargs)
        if r.status_code == 429:
            st.warning("Rate limit exceeded. Please try again later.")
            return None
        if r.status_code == 401:
            st.error("Invalid API key.")
            return None
        if not r.ok:
            st.error(f"Error {r.status_code}: {r.json().get('detail', r.text)}")
            return None
        return r.json()
    except requests.exceptions.ConnectionError:
        st.error("Cannot reach backend. Is it running?")
        return None


st.title("Employee Knowledge Assistant")

tab_ask, tab_search, tab_records, tab_add, tab_docs = st.tabs(
    ["💬 Ask", "🔍 Search", "📋 Records", "➕ Add Data", "📄 Documents"]
)

# ================= ASK =================
with tab_ask:
    st.subheader("Ask a question (Graph RAG)")
    examples = [
        "Who reports to Rahul Sharma?",
        "Which employees know Python?",
        "Who is working on Project Alpha?",
        "Which employees belong to the Data Science department?",
        "Who can replace an employee with FastAPI and Neo4j skills?",
        "What is the annual leave policy?",
    ]
    example = st.selectbox("Try an example question", ["(type your own)"] + examples)
    question = st.text_input("Your question", value="" if example == "(type your own)" else example)

    if st.button("Ask", type="primary", disabled=not question.strip()):
        with st.spinner("Retrieving from vector DB + graph DB and generating answer..."):
            data = api("POST", "/ask", json={"question": question, "top_k": 5})
        if data:
            st.markdown("### Answer")
            st.info(data["answer"])

            col1, col2 = st.columns(2)
            with col1:
                st.markdown("#### 📚 Source documents (vector search)")
                if data["sources"]:
                    for s in data["sources"]:
                        with st.expander(f"{s['document_title']}  ·  similarity {s['score']:.3f}"):
                            st.write(s["text"])
                else:
                    st.caption("No sources retrieved.")
            with col2:
                st.markdown("#### 🕸️ Graph facts (Neo4j)")
                if data["graph_entities"]:
                    st.caption("Entities detected: " + ", ".join(data["graph_entities"]))
                if data["graph_facts"]:
                    df = pd.DataFrame(data["graph_facts"])
                    st.dataframe(df, use_container_width=True, hide_index=True)
                else:
                    st.caption("No graph facts matched.")

# ================= SEARCH =================
with tab_search:
    st.subheader("Semantic search (pgvector)")
    q = st.text_input("Search query", placeholder="e.g. kubernetes migration, leave policy, churn model")
    top_k = st.slider("Results", 1, 10, 5)
    if st.button("Search", disabled=not q.strip()):
        data = api("POST", "/search", json={"query": q, "top_k": top_k})
        if data:
            if not data["results"]:
                st.caption("No results.")
            for r_ in data["results"]:
                with st.expander(f"{r_['document_title']}  ·  similarity {r_['score']:.3f}"):
                    st.write(r_["text"])

# ================= RECORDS =================
with tab_records:
    col1, col2 = st.columns([3, 1])
    with col2:
        if st.button("🔄 Refresh"):
            st.rerun()

    st.subheader("Employees")
    emps = api("GET", "/employees")
    if emps:
        st.dataframe(pd.DataFrame(emps), use_container_width=True, hide_index=True)

        st.markdown("##### Employee relationships (Neo4j)")
        emp_map = {f"{e['name']} (#{e['id']})": e["id"] for e in emps}
        pick = st.selectbox("Select employee", list(emp_map.keys()))
        if st.button("Show relationships"):
            rels = api("GET", f"/employees/{emp_map[pick]}/relationships")
            if rels and rels["relationships"]:
                st.dataframe(pd.DataFrame(rels["relationships"]),
                             use_container_width=True, hide_index=True)
            elif rels:
                st.caption("No relationships found in the graph.")

    st.subheader("Projects")
    projs = api("GET", "/projects")
    if projs:
        st.dataframe(pd.DataFrame(projs), use_container_width=True, hide_index=True)

    st.subheader("Departments")
    depts = api("GET", "/departments")
    if depts:
        st.dataframe(pd.DataFrame(depts), use_container_width=True, hide_index=True)

# ================= ADD DATA =================
with tab_add:
    c1, c2 = st.columns(2)

    with c1:
        st.subheader("Add employee")
        with st.form("emp_form"):
            e_name = st.text_input("Name *")
            e_email = st.text_input("Email *")
            e_role = st.text_input("Role")
            e_dept = st.text_input("Department")
            e_mgr = st.text_input("Manager email")
            e_skills = st.text_input("Skills (comma-separated)")
            e_projects = st.text_input("Projects (comma-separated)")
            if st.form_submit_button("Create employee"):
                payload = {
                    "name": e_name, "email": e_email, "role": e_role,
                    "department": e_dept, "manager_email": e_mgr,
                    "skills": [s.strip() for s in e_skills.split(",") if s.strip()],
                    "projects": [p.strip() for p in e_projects.split(",") if p.strip()],
                }
                if api("POST", "/employees", json=payload):
                    st.success(f"Employee '{e_name}' created in Postgres + Neo4j.")

    with c2:
        st.subheader("Add project")
        with st.form("proj_form"):
            p_name = st.text_input("Project name *")
            p_desc = st.text_area("Description")
            p_dept = st.text_input("Department")
            p_status = st.selectbox("Status", ["active", "planning", "completed"])
            if st.form_submit_button("Create project"):
                payload = {"name": p_name, "description": p_desc,
                           "department": p_dept, "status": p_status}
                if api("POST", "/projects", json=payload):
                    st.success(f"Project '{p_name}' created.")

        st.subheader("Add department")
        with st.form("dept_form"):
            d_name = st.text_input("Department name *")
            d_desc = st.text_area("Description", key="dept_desc")
            if st.form_submit_button("Create department"):
                if api("POST", "/departments", json={"name": d_name, "description": d_desc}):
                    st.success(f"Department '{d_name}' created.")

# ================= DOCUMENTS =================
with tab_docs:
    c1, c2 = st.columns(2)

    with c1:
        st.subheader("Upload document")
        st.caption("Content is chunked, embedded with text-embedding-3-small and stored in pgvector.")
        with st.form("doc_form"):
            d_title = st.text_input("Title *")
            d_type = st.selectbox("Type", ["general", "employee", "project", "policy"])
            d_entity = st.text_input("Related entity (employee/project/department name)")
            uploaded = st.file_uploader("Or upload a .txt / .md file", type=["txt", "md"])
            d_content = st.text_area("Content *", height=200)
            if st.form_submit_button("Ingest document"):
                content = d_content
                if uploaded is not None and not content.strip():
                    content = uploaded.read().decode("utf-8", errors="ignore")
                if not d_title.strip() or not content.strip():
                    st.error("Title and content are required.")
                else:
                    with st.spinner("Chunking and embedding..."):
                        res = api("POST", "/documents", json={
                            "title": d_title, "doc_type": d_type,
                            "related_entity": d_entity, "content": content,
                        })
                    if res:
                        st.success(f"Document '{d_title}' ingested (id={res['id']}).")

    with c2:
        st.subheader("Stored documents")
        docs = api("GET", "/documents")
        if docs:
            st.dataframe(pd.DataFrame(docs), use_container_width=True, hide_index=True)

        st.subheader("System stats")
        stats = api("GET", "/stats")
        if stats:
            m1, m2, m3 = st.columns(3)
            m1.metric("Employees", stats["employees"])
            m2.metric("Documents", stats["documents"])
            m3.metric("Chunks", stats["chunks"])
            m1.metric("Projects", stats["projects"])
            m2.metric("Graph nodes", stats["graph"]["nodes"])
            m3.metric("Graph edges", stats["graph"]["relationships"])
