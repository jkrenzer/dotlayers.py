#!/bin/sh
set -eu
if [ "${1:-}" != mcp-services ]; then
    exec "$@"
fi
cd "$WORKSPACE"
service_dir=$(mktemp -d /tmp/dot-agents-services.XXXXXX)
cp -R /etc/dot-agents/services/. "$service_dir/"
exec s6-svscan "$service_dir"
