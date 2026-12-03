#!/usr/bin/env bash
# ============================================================
# Lumina 独立镜像构建脚本
# 分别构建：前端 / 网关 / 后端（business-base、agent-service）
#
# 用法：
#   ./scripts/build-images.sh                # 构建全部镜像
#   ./scripts/build-images.sh frontend       # 仅构建前端
#   ./scripts/build-images.sh gateway        # 仅构建网关
#   ./scripts/build-images.sh backend        # 仅构建两个后端服务
#   TAG=1.0.0 ./scripts/build-images.sh      # 指定镜像 tag
# ============================================================
set -euo pipefail

# 定位项目根目录（本脚本位于 <root>/scripts/）
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT_DIR}"

TAG="${TAG:-latest}"
REGISTRY="${REGISTRY:-}"          # 可选镜像仓库前缀，如 REGISTRY=registry.lumina.com/lumina
TARGET="${1:-all}"

# 镜像名映射：<逻辑名>|<镜像名>|<Dockerfile 路径>|<构建上下文>
SERVICES=(
  "frontend|lumina-frontend|lumina-frontend/Dockerfile|lumina-frontend"
  "gateway|lumina-gateway|lumina-gateway/Dockerfile|."
  "backend|lumina-business-base|lumina-modules/lumina-business-base/Dockerfile|."
  "backend|lumina-agent-service|lumina-modules/lumina-business-agent/Dockerfile|."
)

build_one() {
  local key="$1" image="$2" dockerfile="$3" context="$4"
  local full="${REGISTRY:+${REGISTRY}/}${image}:${TAG}"

  echo "=============================================="
  echo ">> 构建镜像: ${full}"
  echo "   Dockerfile: ${dockerfile}  上下文: ${context}"
  echo "=============================================="
  docker build -f "${dockerfile}" -t "${full}" "${context}"
  echo ">> 完成: ${full}"
  echo
}

echo "项目根目录: ${ROOT_DIR}"
echo "镜像 tag   : ${TAG}"
echo "目标       : ${TARGET}"
echo

case "${TARGET}" in
  frontend|gateway|backend)
    for entry in "${SERVICES[@]}"; do
      IFS='|' read -r key image dockerfile context <<< "${entry}"
      [ "${key}" = "${TARGET}" ] && build_one "${key}" "${image}" "${dockerfile}" "${context}"
    done
    ;;
  all)
    for entry in "${SERVICES[@]}"; do
      IFS='|' read -r key image dockerfile context <<< "${entry}"
      build_one "${key}" "${image}" "${dockerfile}" "${context}"
    done
    ;;
  *)
    echo "未知目标: ${TARGET}（可选: all|frontend|gateway|backend）" >&2
    exit 1
    ;;
esac

echo "=============================================="
echo "已构建镜像列表："
docker images --format '{{.Repository}}:{{.Tag}}\t{{.Size}}\t{{.CreatedSince}}' \
  | grep -E "lumina-(frontend|gateway|business-base|agent-service)" || true
echo "=============================================="
