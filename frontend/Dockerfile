FROM python:3.12-slim

WORKDIR /app

ENV STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    STREAMLIT_SERVER_FILE_WATCHER_TYPE=none

RUN pip install --no-cache-dir \
    streamlit==1.41.1 \
    requests==2.32.3 \
    pandas==2.2.3 \
    "numpy==1.26.4" \
    "pyarrow==19.0.1"

COPY frontend/ frontend/

EXPOSE 8501

CMD ["streamlit", "run", "frontend/streamlit_app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
