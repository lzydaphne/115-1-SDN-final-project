#!/usr/bin/env bash
# 啟動開發用 container：repo 掛在 /work。Mininet 需要 --privileged（只影響 container 內的網路）。
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
IMAGE="${IMAGE:-sdn-p4-env}"
exec docker run --rm -it --privileged \
    -v "$REPO":/work -w /work \
    --name "sdn-p4-$(id -un)" \
    "$IMAGE" "${@:-bash}"
