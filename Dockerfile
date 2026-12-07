FROM python:3.12-slim-bookworm

# Node/npx from official image
COPY --from=node:22-bookworm-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:22-bookworm-slim /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -sf /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -sf /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && node -v && npm -v && npx -v

WORKDIR /app
COPY requirements.txt ./
COPY app ./app

# uv from PyPI (без ghcr.io — часто режется файрволом)
RUN pip install --no-cache-dir uv \
    && uv venv /app/.venv
ENV VIRTUAL_ENV=/app/.venv
ENV PATH="/app/.venv/bin:/usr/local/bin:/usr/bin:/bin"

RUN uv pip install -r requirements.txt \
    && npx -y @microsoft/postgres-mcp --help >/dev/null

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
