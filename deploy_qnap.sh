#!/usr/bin/env bash
# TVdda -> QNAP NAS (192.168.0.23) 원클릭 동기화, VAAPI Docker 빌드/실행 및 외부 HTTPS(Tailscale Funnel) 배포 스크립트
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NAS_USER="${1:-bilief}"
NAS_HOST="${2:-192.168.0.23}"
ZIP_PATH="/tmp/tvwa-webapp-nas.zip"

echo "=== [1/3] 배포 패키지 최신화 ==="
rm -f "$ZIP_PATH"
(cd "$(dirname "$APP_DIR")" && zip -rq "$ZIP_PATH" "$(basename "$APP_DIR")" -x "*/.git/*" "*/__pycache__/*" "*/tunnel.log" "*/server.log" "*.bak")

echo "=== [2/3] QNAP NAS (${NAS_USER}@${NAS_HOST}:/share/Container/tvwa-webapp) 동기화 ==="
ssh "${NAS_USER}@${NAS_HOST}" "mkdir -p /share/Container/tvwa-webapp"
if command -v rsync >/dev/null 2>&1 && ssh "${NAS_USER}@${NAS_HOST}" "command -v rsync >/dev/null 2>&1"; then
    rsync -avz --delete --exclude '.git' --exclude '__pycache__' --exclude 'tunnel.log' --exclude 'server.log' --exclude '*.bak' "$APP_DIR/" "${NAS_USER}@${NAS_HOST}:/share/Container/tvwa-webapp/"
else
    scp "$ZIP_PATH" "${NAS_USER}@${NAS_HOST}:/share/Container/tvwa-webapp-nas.zip"
    ssh "${NAS_USER}@${NAS_HOST}" '
        cd /share/Container
        rm -rf tvwa-webapp-tmp && mkdir -p tvwa-webapp-tmp
        unzip -q -o tvwa-webapp-nas.zip -d tvwa-webapp-tmp
        cp -rf tvwa-webapp-tmp/*/* tvwa-webapp/
        rm -rf tvwa-webapp-tmp
    '
fi
rm -f "$ZIP_PATH"

echo "=== [3/3] QNAP NAS VAAPI Docker 이미지 빌드 및 컨테이너(포트 18080) 재시작 ==="
ssh "${NAS_USER}@${NAS_HOST}" '
    set -e
    export PATH="/share/CACHEDEV1_DATA/.qpkg/Tailscale:/share/CACHEDEV1_DATA/.qpkg/container-station/bin:/usr/local/bin:$PATH"
    export DOCKER_CONFIG="/tmp/.docker_tvwa"
    mkdir -p "$DOCKER_CONFIG"
    cd /share/Container/tvwa-webapp
    docker build -t tvwa-webapp:latest .
    docker rm -f tvwa >/dev/null 2>&1 || true
    VAAPI_ARGS=""
    if [ -e /dev/dri/renderD128 ]; then
        VAAPI_ARGS="--device /dev/dri:/dev/dri"
    fi
    docker run -d \
        --name tvwa \
        --restart unless-stopped \
        $VAAPI_ARGS \
        -p 18080:8080 \
        -w /app \
        -v /share/Container/tvwa-webapp:/app \
        tvwa-webapp:latest \
        python -u server.py
    for _ in 1 2 3 4 5 6 7 8 9 10; do
        if wget -qO- http://127.0.0.1:18080/api/health >/dev/null 2>&1 || curl -sf http://127.0.0.1:18080/api/health >/dev/null 2>&1; then
            break
        fi
        sleep 1
    done
    echo "Health check:"
    wget -qO- http://127.0.0.1:18080/api/health || curl -sf http://127.0.0.1:18080/api/health || true
    echo ""
    echo "✅ QNAP NAS TVdda VAAPI 경량 스트리밍 배포 완료!"
'
