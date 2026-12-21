# Commercelogica MCP server over stdio, built from this repository (used by Glama and for local runs).
# docker build -t commercelogica-mcp . && docker run -i --rm commercelogica-mcp
# No ports, no secrets: the server reads the public API at https://commercelogica.com/api/v1.
FROM python:3.12-slim

WORKDIR /app
COPY . .
RUN pip install --no-cache-dir . \
    && useradd --create-home --uid 10001 mcp

USER mcp

ENTRYPOINT ["commercelogica-mcp"]
