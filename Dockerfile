FROM python:3.12.10-slim@sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY mcp_server ./mcp_server
COPY prompts ./prompts
COPY data ./data
COPY simulator ./simulator
# Evaluation cases are deliberately not copied: held-out data never ships with the agent.
RUN useradd --uid 10001 --no-create-home app && mkdir -p /srv/var && chown app /srv/var
USER 10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
