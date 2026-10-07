# One image for every treasury service. Build context is src/ so agent instructions, the proposal schema and the
# policy catalogue ship inside the image:  az acr build -r <acr> -t treasury-services:<tag> -f services/Dockerfile src
# Pick the service at run time with SERVICE=control_api | agent_runner | policy_engine | portal_app,
# or run the SQL migrator job with:  python -m treasury_services.migrate
FROM mcr.microsoft.com/mirror/docker/library/python:3.12-slim

# Runtime libraries for the ODBC driver bundled with mssql-python (Entra token authentication).
RUN apt-get update \
 && apt-get install -y --no-install-recommends libltdl7 libkrb5-3 libgssapi-krb5-2 \
 && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TREASURY_ASSETS=/app/assets \
    SERVICE=control_api \
    PORT=8080

WORKDIR /app
COPY services/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY agents/ /app/assets/agents/
COPY control-plane/policy/ /app/assets/control-plane/policy/
COPY services/treasury_services/ /app/treasury_services/

RUN useradd --uid 10001 --no-create-home treasury
USER 10001
EXPOSE 8080

CMD ["sh", "-c", "exec uvicorn treasury_services.${SERVICE}:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
