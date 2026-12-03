# syntax=docker/dockerfile:1
ARG PYTHON_IMAGE=python:3.14-slim-bookworm
ARG AGENT_TOOLS_IMAGE=dot-agents-agent-tools:local

FROM ${AGENT_TOOLS_IMAGE} AS agent-tools

FROM ${PYTHON_IMAGE} AS devcontainer
ARG POETRY_VERSION=2.2.1
ARG DEB_DIR=/debs
ENV VIRTUAL_ENV=/opt/venv \
    WORKSPACE=/workspaces/dotlayers.py \
    POETRY_VIRTUALENVS_CREATE=false POETRY_NO_INTERACTION=1 \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
    
ENV PATH="/opt/venv/bin:${PATH}"
WORKDIR ${WORKSPACE}

RUN --mount=type=bind,from=agent-tools,source=${DEB_DIR},target=/tmp/agent-tools-debs \
    for package in caut mdq agentic-memory-mcp agentic-memory-cli mcp-agent-mail mcp-agent-mail-cli; do \
        test -f "/tmp/agent-tools-debs/${package}.deb" || exit 1; \
    done \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        bash-completion build-essential ca-certificates curl git jq openssh-client ripgrep sudo s6 tini \
        /tmp/agent-tools-debs/*.deb \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 vscode \
    && useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash vscode \
    && printf 'vscode ALL=(root) NOPASSWD:ALL\n' > /etc/sudoers.d/devcontainer \
    && chmod 0440 /etc/sudoers.d/devcontainer \
    && git config --system --add safe.directory "${WORKSPACE}" \
    && python -m venv /opt/poetry \
    && /opt/poetry/bin/pip install --no-cache-dir "poetry==${POETRY_VERSION}" \
    && ln -s /opt/poetry/bin/poetry /usr/local/bin/poetry \
    && python -m venv "${VIRTUAL_ENV}" \
    && chown vscode:vscode "${WORKSPACE}"

COPY pyproject.toml poetry.lock ./
RUN --mount=type=cache,target=/root/.cache/pypoetry,sharing=locked \
    poetry check --lock && poetry sync --no-root --extras search \
    && chown -R vscode:vscode "${VIRTUAL_ENV}"

COPY .docker/verify-environment.py /usr/local/share/dot-agents/verify-environment.py
ARG SERENA_REF=0cef825f802d5323f8cb4bda3a5af52bf704770f
RUN python -m venv /opt/mcp \
    && /opt/mcp/bin/pip install --no-cache-dir \
        "git+https://github.com/oraios/serena@${SERENA_REF}" \
    && mkdir -p /home/vscode/.local/share/dot-agents \
    && chown vscode:vscode /home/vscode/.local/share/dot-agents
ENV MCP_DATA_DIR=/home/vscode/.local/share/dot-agents
COPY .docker/services/ /etc/dot-agents/services/
COPY .docker/entrypoint.sh /usr/local/bin/dot-agents-entrypoint
COPY .docker/check-mcp.py /usr/local/share/dot-agents/check-mcp.py
RUN chmod +x /usr/local/bin/dot-agents-entrypoint /etc/dot-agents/services/*/run
USER vscode
RUN python /usr/local/share/dot-agents/verify-environment.py
ENTRYPOINT ["/usr/bin/tini", "-g", "--", "/usr/local/bin/dot-agents-entrypoint"]
CMD ["mcp-services"]
