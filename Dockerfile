# AEGIS online demo image (decisions D-063 / D-064). Built from the git branch v2 (v1 for the datathon submission), no Node needed:
# the React interface is already built in web/dist. The answer key (data/sealed) is NEVER copied:
# only the folders listed below are copied, .dockerignore excludes it again, and the app refuses
# to start in public mode if it is present.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    AEGIS_PUBLIC_MODE=1

WORKDIR /app

# Dependencies first (cached layer). All pinned packages have Linux wheels for Python 3.12
# (numpy, scipy, scikit-learn, pandas, ruptures): no compiler is needed.
COPY requirements.txt pyproject.toml ./
RUN pip install --only-binary=:all: -r requirements.txt

# Application code, settings, public data and the official runs only (whitelist).
COPY aegis/ aegis/
COPY api/ api/
COPY config/ config/
COPY web/dist/ web/dist/
COPY data/reference/ data/reference/
COPY data/test/ data/test/
COPY data/imported/README.md data/imported/README.md
COPY runs/ runs/
COPY reviewer_time/ reviewer_time/

# Run as a normal user; the folders the app writes to belong to it (temporary storage on free hosts).
# users/ (V2 accounts, D-078) starts EMPTY - never copied from the team PC (.dockerignore); the superadmin
# is created on first start. To keep accounts across rebuilds, mount a volume and set AEGIS_USERS_DIR.
# config/ belongs to the app user too: an approved settings change writes a NEW profile file there (D-080).
RUN useradd --create-home --uid 10001 aegis \
    && mkdir -p governance runs data/imported reviewer_time users \
    && chown -R aegis:aegis runs data/imported governance reviewer_time users config
USER aegis

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT','8000'), timeout=4)" || exit 1

# The host gives the port in $PORT. D-25: forwarded headers are trusted only from the proxy addresses in
# FORWARDED_ALLOW_IPS (uvicorn's own variable, default 127.0.0.1), never "*" (the client could choose its
# address). Behind Caddy set AEGIS_TRUST_PROXY=1: AEGIS then takes the address Caddy appended.
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
