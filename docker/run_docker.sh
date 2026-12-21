#!/usr/bin/env bash
# 啟動開發用 container：repo 掛在 /work。Mininet 需要 --privileged（只影響 container 內的網路）。
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
IMAGE="${IMAGE:-sdn-p4-env}"
# DEMO_PORT=8099 ./docker/run_docker.sh  -> the demo dashboard is reachable from the host browser
PORT_ARGS=()
if [ -n "${DEMO_PORT:-}" ]; then PORT_ARGS=(-p "127.0.0.1:${DEMO_PORT}:${DEMO_PORT}"); fi
exec docker run --rm -it --privileged ${PORT_ARGS[@]+"${PORT_ARGS[@]}"} \
    -v "$REPO":/work -w /work \
    --name "sdn-p4-$(id -un)" \
    "$IMAGE" "${@:-bash}"
