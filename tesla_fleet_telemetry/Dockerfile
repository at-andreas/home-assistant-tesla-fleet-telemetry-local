FROM tesla/fleet-telemetry:v0.9.4 AS upstream
FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates openssl libstdc++6 && rm -rf /var/lib/apt/lists/*
COPY --from=upstream /fleet-telemetry /usr/local/bin/fleet-telemetry
COPY start.py /usr/local/bin/start.py
# The official binary is built against the Debian 12 runtime. Fail early on a missing shared library.
RUN test -x /usr/local/bin/fleet-telemetry && (ldd /usr/local/bin/fleet-telemetry > /tmp/linked-libraries 2>&1 || true) && ! grep -q 'not found' /tmp/linked-libraries && rm -f /tmp/linked-libraries
ENV PYTHONUNBUFFERED=1 SUPPRESS_TLS_HANDSHAKE_ERROR_LOGGING=true
EXPOSE 8443/tcp
ENTRYPOINT ["python3", "/usr/local/bin/start.py"]
