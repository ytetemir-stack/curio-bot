#!/usr/bin/env bash
# Сборка и запуск CURIO на сервере. Из папки бота:
#   bash deploy/run.sh              установить или обновить
#   bash deploy/run.sh --restart    перезапустить (например, после правки .env)
#   bash deploy/run.sh --rollback   вернуть прошлый образ
# Работает только с контейнером и образом curio-bot, другие боты не затрагиваются.
# База лежит в data/curio.db на сервере, копии перед каждым запуском в backups/.
set -euo pipefail

NAME="curio-bot"
BOT_UID=10001
MEMORY="${MEMORY:-384m}"
CPUS="${CPUS:-0.5}"
KEEP_BACKUPS=10
WAIT_SECONDS="${WAIT_SECONDS:-60}"

APP="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP"
MODE="${1:-}"
case "$MODE" in ""|--restart|--rollback) ;; *) echo "Неизвестный параметр: $MODE"; exit 1 ;; esac

die() { echo "❌ $*"; exit 1; }
image_id() { docker image inspect -f '{{.Id}}' "$NAME:$1"; }
has_image() { docker image inspect "$NAME:$1" >/dev/null 2>&1; }

# --- проверка .env (значения не печатаются) ---
[ -f .env ] || die "Нет файла .env. Создай: cp .env.example .env && nano .env"
chmod 600 .env
value() { { grep -E "^$1=" .env || true; } | tail -n1 | cut -d= -f2-; }
if grep -q $'\r' .env; then die "В .env переводы строк Windows. Исправь: sed -i 's/\r\$//' .env"; fi
if grep -qE "^[A-Z_]+=([[:space:]\"']|.*[[:space:]\"']\$)" .env; then
    die "В .env есть значение с кавычкой или пробелом по краям. Пиши так: BOT_TOKEN=значение"
fi
PROVIDER="$(value AI_PROVIDER)"
case "${PROVIDER:-gemini}" in
    gemini) KEY=GEMINI_API_KEY ;;
    claude) KEY=ANTHROPIC_API_KEY ;;
    *) die "AI_PROVIDER должен быть gemini или claude" ;;
esac
for name in BOT_TOKEN UID_SALT "$KEY"; do
    [ -n "$(value "$name")" ] || die "В .env не заполнено: $name"
done

# --- образ ---
case "$MODE" in
    --rollback)
        has_image prev || die "Прошлого образа нет"
        docker tag "$NAME:prev" "$NAME:latest" ;;
    --restart)
        has_image latest || die "Бот ещё не установлен, запусти без --restart" ;;
    *)
        # метка :old удерживает прошлый образ на время сборки, иначе Docker его удалит
        if has_image latest; then docker tag "$NAME:latest" "$NAME:old"; fi
        docker build -t "$NAME:latest" .
        if has_image old; then
            if [ "$(image_id old)" != "$(image_id latest)" ]; then docker tag "$NAME:old" "$NAME:prev"; fi
            docker rmi "$NAME:old" >/dev/null
        fi ;;
esac

# --- база: остановить бота, снять копию ---
docker stop "$NAME" >/dev/null 2>&1 || true
docker rm "$NAME" >/dev/null 2>&1 || true
mkdir -p data backups
chmod 700 data backups
if [ -f data/curio.db ]; then
    cp -a data "backups/$(date +%Y%m%d-%H%M%S)"
    ls -1d backups/*/ | sort | head -n "-$KEEP_BACKUPS" | xargs -r rm -rf
fi
chown -R "$BOT_UID:$BOT_UID" data

# --- запуск: не от root, файловая система только для чтения, кроме data ---
docker run -d --name "$NAME" \
    --restart unless-stopped \
    --env-file .env \
    -e DB_PATH=/app/data/curio.db \
    -v "$APP/data:/app/data" \
    --user "$BOT_UID:$BOT_UID" \
    --read-only --tmpfs /tmp \
    --cap-drop ALL --security-opt no-new-privileges \
    --memory "$MEMORY" --cpus "$CPUS" --pids-limit 100 \
    --log-opt max-size=5m --log-opt max-file=3 \
    "$NAME:latest" >/dev/null

echo "Жду запуска (до $WAIT_SECONDS секунд)..."
for _ in $(seq 1 $((WAIT_SECONDS / 2))); do
    sleep 2
    LOG="$(docker logs "$NAME" 2>&1)"
    if grep -q "Run polling for bot" <<<"$LOG"; then
        sleep 5    # второй экземпляр с тем же токеном виден только после первого запроса
        LOG="$(docker logs "$NAME" 2>&1)"
        if grep -q "TelegramConflictError" <<<"$LOG"; then
            docker stop "$NAME" >/dev/null
            die "Этот токен уже использует другая копия бота. Останови её и запусти: bash deploy/run.sh --restart"
        fi
        echo "✅ CURIO работает"
        docker ps --filter "name=^/$NAME\$" --format '{{.Names}}: {{.Status}}'
        exit 0
    fi
    [ "$(docker inspect -f '{{.RestartCount}}' "$NAME")" -lt 2 ] || break
done

docker stop "$NAME" >/dev/null 2>&1 || true
echo "Последние строки лога:"
docker logs --tail 5 "$NAME" 2>&1
die "Бот не поднялся, контейнер остановлен. TelegramUnauthorizedError значит, что неверный BOT_TOKEN. После неудачного обновления вернуть прошлую версию: bash deploy/run.sh --rollback"
