#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DATA_ROOT="${DATA_ROOT:-$ROOT_DIR/data}"

echo "=== YAROVISION Harness · macOS Host Check (Phase 0) ==="

check_cmd() {
  local name="$1"
  if command -v "$name" >/dev/null 2>&1; then
    printf "[OK]   %-12s -> %s\n" "$name" "$(command -v "$name")"
  else
    printf "[MISS] %-12s (не знайдено)\n" "$name"
  fi
}

for cmd in docker node pnpm python3 uv ffmpeg claude opencode exiftool; do
  check_cmd "$cmd"
done

echo ""
echo "--- Docker Compose ---"
if docker compose version >/dev/null 2>&1; then
  docker compose version
else
  echo "[WARN] 'docker compose' недоступний або Docker/OrbStack не запущено"
fi

echo ""
echo "--- Вільне місце на диску ---"
df -h "$ROOT_DIR" | awk 'NR==1 || NR==2 {print}'

echo ""
echo "--- Створення директорій DATA_ROOT ($DATA_ROOT) ---"
mkdir -p \
  "$DATA_ROOT/media/inbox" \
  "$DATA_ROOT/media/working" \
  "$DATA_ROOT/media/outbox" \
  "$DATA_ROOT/media/tmp" \
  "$DATA_ROOT/paperclip" \
  "$DATA_ROOT/arcreel" \
  "$DATA_ROOT/voicestudio" \
  "$DATA_ROOT/models/upscayl" \
  "$DATA_ROOT/memory" \
  "$DATA_ROOT/redis" \
  "$DATA_ROOT/backups"
echo "[OK] Директорії перевірено/створено."

echo ""
echo "--- Налаштування сну macOS (pmset -g) ---"
pmset -g | grep -E "sleep|displaysleep" || true
