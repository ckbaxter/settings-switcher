#!/usr/bin/env bash
# Starttest für lokal gebaute Images (in docker-image.yml und dependency-release.yml):
# scripts/smoke_test.sh <runner> <editor> <recorder>
set -euo pipefail

NAME="smoke-$$"
cleanup() { docker rm -f "$NAME" >/dev/null 2>&1 || true; }
trap cleanup EXIT

# wait_for <url>: wartet, bis die Anwendung im Container antwortet
wait_for() {
  for _ in $(seq 1 30); do
    if docker exec "$NAME" python3 -c "import urllib.request; urllib.request.urlopen('$1', timeout=4)" 2>/dev/null; then
      return 0
    fi
    sleep 2
  done
  echo "✗ Starttest fehlgeschlagen: $1 antwortet nicht"
  docker logs "$NAME" || true
  return 1
}

RUNNER=${1:?Runner-Image fehlt}
EDITOR_IMAGE=${2:?Editor-Image fehlt}
RECORDER=${3:?Recorder-Image fehlt}

# Chromium starten: fällt auf, wenn Playwright-Paket und Browser im Image nicht zusammenpassen.
for IMAGE in "$RUNNER" "$RECORDER"; do
  docker run --rm --entrypoint python3 "$IMAGE" -c \
    "from playwright.sync_api import sync_playwright; p = sync_playwright().start(); p.chromium.launch().close(); p.stop()"
  echo "✓ Chromium startet in $IMAGE"
done

for IMAGE in "$EDITOR_IMAGE" "$RECORDER"; do
  docker run -d --name "$NAME" --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true \
    -e EDITOR_TOKEN=smoke-test-token-123456 -e SWITCHER_ALLOWED_HOSTS=192.0.2.1 "$IMAGE" >/dev/null
  wait_for http://127.0.0.1:8080/
  echo "✓ $IMAGE antwortet"
  cleanup
done
echo "✓ Starttest bestanden"
