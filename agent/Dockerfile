# Research agent image: one Cloud Run job execution = one research run.
#
# Contents: Python (the research scripts), Node and a pinned Claude Code CLI,
# git and the GitHub CLI. No credentials are baked in: Vertex AI access comes
# from the job's service account, and the GitHub token arrives at run time as
# an environment variable from Secret Manager.
#
# Build from the repository root:
#   docker build -f agent/Dockerfile -t research-agent agent/

FROM python:3.12-slim-bookworm

ARG CLAUDE_CODE_VERSION=2.1.332

# Node comes from the official image rather than a third-party apt repo.
COPY --from=node:22-bookworm-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:22-bookworm-slim /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl git gnupg \
 && curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
      -o /usr/share/keyrings/githubcli-archive-keyring.gpg \
 && echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
      > /etc/apt/sources.list.d/github-cli.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends gh \
 && rm -rf /var/lib/apt/lists/*

RUN npm install -g --no-fund --no-audit @anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Claude Code refuses to skip permission prompts as root, so the run is a
# normal user. It owns only its home and the work directory.
RUN useradd --create-home --uid 10001 agent \
 && mkdir -p /work && chown agent:agent /work
COPY --chown=agent:agent prompt.md run.py /opt/agent/
COPY --chown=agent:agent settings.json /home/agent/.claude/settings.json

USER agent
WORKDIR /work
ENV PYTHONUNBUFFERED=1 \
    DISABLE_AUTOUPDATER=1 \
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
    CLAUDE_CODE_USE_VERTEX=1 \
    CLOUD_ML_REGION=global \
    ANTHROPIC_MODEL=claude-sonnet-5-5 \
    ANTHROPIC_DEFAULT_SONNET_MODEL=claude-sonnet-5-5 \
    ANTHROPIC_DEFAULT_OPUS_MODEL=claude-opus-5-5

ENTRYPOINT ["python", "/opt/agent/run.py"]
