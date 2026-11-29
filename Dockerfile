# Gemini CLI with the skills of this repository, ready to play Connect 4 on a connect4-api server.
FROM node:22-bookworm-slim

ARG GEMINI_CLI_VERSION=0.71.1

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python-is-python3 ripgrep ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN npm install -g "@google/gemini-cli@${GEMINI_CLI_VERSION}" && npm cache clean --force

# System settings and admin policies: they take precedence over user and workspace ones. Gemini CLI ignores them unless
# they're owned by root and not writable by others.
COPY docker/settings.json docker/policies.toml /tmp/gemini/
RUN install -D -m 644 /tmp/gemini/settings.json /etc/gemini-cli/settings.json \
    && install -D -m 644 /tmp/gemini/policies.toml /etc/gemini-cli/policies/connect4.toml \
    && rm -r /tmp/gemini
COPY connect4-player /workspace/.gemini/skills/connect4-player

ENV GEMINI_CLI_TRUST_WORKSPACE=true \
    GEMINI_SANDBOX=false \
    C4_URL=http://host.docker.internal:8000

USER node
WORKDIR /workspace
ENTRYPOINT ["gemini"]
