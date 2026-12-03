# agent-tools: single source of truth for the CLI tools agents use (caut, mdq).
# Builds them from pinned git refs into .deb packages and ships ONLY the debs in
# a FROM-scratch image (a pure artifact carrier; it cannot be run).
#
# Build (the devcontainers do this via `initializeCommand`, layers are cached):
#   docker build -f .docker/agent-tools.Dockerfile -t ${containerEnv:AGENT_TOOLS_IMAGE} .docker
# Consume (see pandoc-env.Dockerfile / python-env.Dockerfile):
#   ARG AGENT_TOOLS_IMAGE=agent-tools:local
#   FROM ${AGENT_TOOLS_IMAGE} AS agent-tools
#   COPY --from=agent-tools ${AGENT_TOOLS_DEB_DIR}/ /tmp/agent-tools-debs/
#   RUN apt-get update && apt-get install -y --no-install-recommends /tmp/agent-tools-debs/*.deb ...
#
# Tunables (docker build --build-arg NAME=value; defaults below):
#   RUST_IMAGE   builder base. Use the OLDEST glibc of all consumers (bookworm:
#                glibc 2.36 <= python:3.12-slim, Ubuntu 24.04) so the binaries run everywhere.
#   DEB_DIR      directory inside the image that holds the .deb files
#   CAUT_REF / MDQ_REF   git commit or tag to build; bump to update a tool
# To add a tool: add an ARG *_REF and a build block below; consumers pick it up unchanged.
ARG RUST_IMAGE=rust:slim-bookworm
ARG DEB_DIR=/debs

FROM ${RUST_IMAGE} AS builder
ARG DEB_DIR
# Native build dependencies of the tools (libsqlite3-dev for caut; g++/make for
# crates with C++ build scripts such as esaxx-rs in agent-mail).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        pkg-config git libssl-dev dpkg-dev libsqlite3-dev g++ make \
    && rm -rf /var/lib/apt/lists/*
RUN cargo install cargo-deb --locked
WORKDIR /build
RUN mkdir -p ${DEB_DIR}

## CAUT (coding agent usage tracker): agent usage and rate limits
ARG CAUT_REF=39a0ddcb2a0032462610073512e422f3d33068f8
RUN git init caut && cd caut \
    && git fetch --depth 1 https://github.com/Dicklesworthstone/coding_agent_usage_tracker "$CAUT_REF" \
    && git checkout --quiet FETCH_HEAD \
    && cargo deb --output ${DEB_DIR}/caut.deb \
    && cd .. && rm -rf caut

## mdq: jq-like queries on Markdown files
ARG MDQ_REF=refs/tags/v0.10.0
RUN git init mdq && cd mdq \
    && git fetch --depth 1 https://github.com/yshavit/mdq "$MDQ_REF" \
    && git checkout --quiet FETCH_HEAD \
    && cargo deb --output ${DEB_DIR}/mdq.deb \
    && cd .. && rm -rf mdq

# agentic-memory: agentic memory for agents
ARG AMEM_REF=refs/tags/v0.2.5
RUN git init amem && cd amem \
    && git fetch --depth 1 https://github.com/agentralabs/agentic-memory.git "$AMEM_REF" \
    && git checkout --quiet FETCH_HEAD \
    && cargo deb -p agentic-memory-mcp --all-features --output ${DEB_DIR}/agentic-memory-mcp.deb \
    && cargo deb -p agentic-memory     --all-features --output ${DEB_DIR}/agentic-memory-cli.deb \
    && cd .. && rm -rf amem

# agent-mail: messaging for agents
# Tags <= v0.1.x depend on unpublished sibling checkouts (../frankentui, ../fastmcp_rust, ...)
# and cannot be built standalone; v0.3.x resolves everything from crates.io/git. Keep >= v0.3.
# Workspace packages: mcp-agent-mail (server binary) and mcp-agent-mail-cli (`am` binary).
# --locked is mandatory (build exactly the tagged Cargo.lock). Needs several GB RAM for the server crate.
ARG AGENT_MAIL_REF=refs/tags/v0.3.40
# Layered so a failure in a late step reuses the earlier ones:
#   1. source checkout   2. dependency download (cargo fetch)   3. compile + package
# Step 3 additionally uses BuildKit cache mounts for the cargo registry and target dir, so even
# a FAILED compile keeps its finished crates and the retry resumes instead of starting over.
# (Cache mounts are not part of the image; build + deb therefore share one RUN.)
WORKDIR /build/agent-mail
RUN git init . \
    && git fetch --depth 1 https://github.com/Dicklesworthstone/mcp_agent_mail_rust.git "$AGENT_MAIL_REF" \
    && git checkout --quiet FETCH_HEAD
RUN --mount=type=cache,target=/usr/local/cargo/registry \
    --mount=type=cache,target=/usr/local/cargo/git \
    cargo fetch --locked
RUN --mount=type=cache,target=/usr/local/cargo/registry \
    --mount=type=cache,target=/usr/local/cargo/git \
    --mount=type=cache,target=/build/agent-mail/target \
    cargo build --locked --release -p mcp-agent-mail -p mcp-agent-mail-cli \
    && cargo deb --no-build -p mcp-agent-mail     --output ${DEB_DIR}/mcp-agent-mail.deb \
    && cargo deb --no-build -p mcp-agent-mail-cli --output ${DEB_DIR}/mcp-agent-mail-cli.deb
WORKDIR /build
RUN rm -rf /build/agent-mail

# Artifact image: just the debs.
FROM scratch
ARG DEB_DIR
COPY --from=builder ${DEB_DIR}/ ${DEB_DIR}/
