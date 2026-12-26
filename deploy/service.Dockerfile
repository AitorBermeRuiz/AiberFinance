# The service's image. Built from the repo root: deploy/compose.yaml names both.

FROM python:3.13-slim AS build
WORKDIR /service
COPY service/pyproject.toml service/uv.lock ./
# The uv that pyproject.toml asks for, so its version is written in one place.
RUN pip install --no-cache-dir --root-user-action=ignore \
  "uv$(sed -n 's/^required-version = "\(.*\)"/\1/p' pyproject.toml)"
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_CACHE=1 UV_PYTHON_DOWNLOADS=never
# The dependencies first: a change to the code alone does not install them again.
RUN uv sync --locked --no-dev --no-install-project
COPY service/src src
RUN uv sync --locked --no-dev --no-editable

FROM python:3.13-slim
# A new volume mounted on one of these takes its owner, so the service can write there. The
# workflow engine, another user, reads the backups: they are encrypted.
RUN useradd --uid 10001 --no-create-home aiberfinance && \
  install -d -o aiberfinance -m 700 /data && install -d -o aiberfinance -m 755 /backups
COPY --from=build /service/.venv /service/.venv
ENV PATH="/service/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER aiberfinance
# Last, because it changes with every build. GET /api/deploy answers it.
ARG AIBERFINANCE_COMMIT=""
ENV AIBERFINANCE_COMMIT=$AIBERFINANCE_COMMIT
# One process: an upload waiting for its preview to be approved lives in its memory.
CMD ["uvicorn", "--factory", "aiberfinance.api:app_from_env", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
