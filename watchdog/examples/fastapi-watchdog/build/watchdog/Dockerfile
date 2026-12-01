# The watchdog — a resident service deployed beside kvstore (see WATCHDOG.md).
#
# The image ships everything a fix attempt needs, so nothing comes from a developer's machine:
#   * git                          — fresh clone / diff / compare-and-swap push
#   * the Claude Code CLI          — the default coding agent and triage backend, headless
#   * the Mistral Vibe CLI         — the alternative coding agent (WATCHDOG_AGENT_BACKEND=vibe)
#   * the app's runtime + test deps — so the smoke gate in the sandbox is real
#
# Build context is the repo root:  docker build -f watchdog/Dockerfile .
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates nodejs npm \
 && rm -rf /var/lib/apt/lists/*
RUN npm install -g @anthropic-ai/claude-code && npm cache clean --force

# Optional second coding agent: Mistral Vibe (WATCHDOG_AGENT_BACKEND=vibe). Its own venv, so its
# dependencies never mix with the app's test runtime. Pinned to the version whose headless flags and
# export.json format the adapter was written and tested against; bump deliberately.
ARG VIBE_VERSION=3.2.0
RUN python -m venv /opt/vibe \
 && /opt/vibe/bin/pip install --no-cache-dir "mistral-vibe==${VIBE_VERSION}" \
 && ln -s /opt/vibe/bin/vibe /usr/local/bin/vibe

# The watched app's runtime + test dependencies (same pins as the app image).
COPY requirements.txt /tmp/app-requirements.txt
RUN pip install --no-cache-dir -r /tmp/app-requirements.txt
COPY watchdog/requirements.txt /tmp/watchdog-requirements.txt
RUN pip install --no-cache-dir -r /tmp/watchdog-requirements.txt

# The coding agent and the smoke gate run as this unprivileged user; the service itself starts as
# root only so it can drop to it per run. /data (state, reports) is 0700 root: unreadable to it.
RUN useradd --create-home --shell /usr/sbin/nologin sandbox \
 && mkdir -p /data /sandboxes && chmod 0700 /data && chmod 0755 /sandboxes

WORKDIR /srv
COPY watchdog ./watchdog

ENV PYTHONUNBUFFERED=1 \
    WATCHDOG_DATA_DIR=/data \
    WATCHDOG_SANDBOX_ROOT=/sandboxes \
    WATCHDOG_SANDBOX_USER=sandbox \
    WATCHDOG_HTTP_PORT=8080

VOLUME ["/data"]
EXPOSE 8080
HEALTHCHECK --interval=60s --timeout=5s --start-period=30s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/healthz').status==200 else 1)"
CMD ["python", "-m", "watchdog"]
