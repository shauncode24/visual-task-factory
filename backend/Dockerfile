# API + CLI image. Build from the repo root: docker build -f backend/Dockerfile .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MPLCONFIGDIR=/tmp/matplotlib \
    VTF_IN_DOCKER=1

WORKDIR /app

# Pinned library versions (the ones recorded with every scene): same spec, same pixels.
COPY backend/constraints.txt backend/constraints.txt
RUN pip install -r backend/constraints.txt

COPY backend/pyproject.toml backend/pyproject.toml
COPY backend/vtf backend/vtf
COPY backend/tests backend/tests
# Editable install keeps ROOT_DIR at /app, so results/, docs/, logs/ and data/ resolve there.
RUN pip install --no-deps -e backend

COPY results results
COPY docs docs
COPY logs logs
COPY SPECIFICATIONS.md IMPLEMENTATION_STEPS.md ./

EXPOSE 8000

# First start on an empty database: load results/db_snapshot and render the images again.
CMD ["sh", "-c", "vtf seed --if-empty && exec uvicorn vtf.api.main:app --host 0.0.0.0 --port 8000"]
