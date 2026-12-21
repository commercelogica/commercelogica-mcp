# Commercelogica MCP server over stdio, installed from PyPI.
# docker build -t commercelogica-mcp . && docker run -i --rm commercelogica-mcp
FROM python:3.12-slim

RUN pip install --no-cache-dir commercelogica-mcp==0.1.0 \
    && useradd --create-home --uid 10001 mcp

USER mcp

ENTRYPOINT ["commercelogica-mcp"]
