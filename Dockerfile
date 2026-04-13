FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml .
COPY src/ src/

RUN pip install --no-cache-dir .

# Log to stderr in container (stdout is the MCP stdio transport)
ENV PROTONMAIL_MCP_LOG=/dev/stderr

ENTRYPOINT ["protonmail-mcp"]
