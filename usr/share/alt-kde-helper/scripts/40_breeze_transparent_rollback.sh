#!/bin/bash
# 40_breeze_transparent_rollback.sh — откат прозрачной панели Breeze.
#
# Удаляет «тонкую» домашнюю тему, созданную скриптом 40 (action),
# возвращая системные фоны Breeze. Перечитывает тему без перезапуска плазмы.
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mОткат: прозрачная панель Breeze\033[0m"
echo -e "\033[1;36m========================================\033[0m"

STATE_DIR="$HOME/.config/alt-kde-helper/state.d"
USER_THEME_DIR="$HOME/.local/share/plasma/desktoptheme"

# Наши файлы фона (относительные пути)
FILES="widgets/panel-background.svgz dialogs/background.svgz widgets/tooltip.svgz \
translucent/widgets/panel-background.svgz translucent/dialogs/background.svgz \
translucent/widgets/tooltip.svgz"

# --- Активная тема ---
THEME="$(kreadconfig6 --file plasmarc --group Theme --key name 2>/dev/null)"
[ -z "$THEME" ] && THEME="default"

DEST="$USER_THEME_DIR/$THEME"
echo -e "\033[1;33m→ Активная тема: $THEME\033[0m"

if [ ! -d "$DEST" ]; then
    echo -e "\033[1;33m⚠ Домашней темы нет — уже системная.\033[0m"
    rm -f "$STATE_DIR/40_breeze_transparent_action.sh"
    rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
    exit 0
fi

# Защита: откатываем только нашу «тонкую» тему (не более наших файлов + metadata.json).
# Если в каталоге есть посторонние файлы — это чужая тема, не трогаем её.
extra=0
while IFS= read -r -d '' f; do
    rel="${f#"$DEST"/}"
    case "$rel" in
        widgets/panel-background.svgz|dialogs/background.svgz|widgets/tooltip.svgz|\
        translucent/widgets/panel-background.svgz|translucent/dialogs/background.svgz|\
        translucent/widgets/tooltip.svgz|metadata.json) ;;
        *) extra=$((extra+1)) ;;
    esac
done < <(find "$DEST" -type f -print0)
if [ "$extra" -gt 0 ]; then
    echo -e "\033[1;33m⚠ В домашней теме «$THEME» есть посторонние файлы ($extra) — не наша тема, не трогаю.\033[0m"
    rm -f "$STATE_DIR/40_breeze_transparent_action.sh"
    rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
    exit 0
fi

# --- Удаляем только НАШИ файлы; каталог убираем, если он опустел ---
removed=0
for f in $FILES; do
    if [ -e "$DEST/$f" ]; then
        rm -f "$DEST/$f"
        removed=$((removed+1))
    fi
done

# metadata.json — только если это наша ссылка
if [ -L "$DEST/metadata.json" ]; then
    rm -f "$DEST/metadata.json"
fi

# Удаляем пустые каталоги (снизу вверх); сам DEST — если пуст
find "$DEST" -depth -type d -empty -delete 2>/dev/null
[ -d "$DEST" ] && rmdir "$DEST" 2>/dev/null

echo -e "\033[1;32m✓ Удалено файлов фона: $removed\033[0m"

# --- Снять флаг ---
rm -f "$STATE_DIR/40_breeze_transparent_action.sh"

# --- Перечитывание темы без перезапуска плазмы ---
# Смена на собственную тему сама не перерисовывает — нужен промежуточный шаг.
# Последовательности подобраны по факту:
#   тёмная  -> breeze-light -> breeze-dark
#   светлая -> breeze-dark -> breeze-light -> default
echo -e "\033[1;33m→ Применение темы...\033[0m"
if [ "$THEME" = "breeze-dark" ]; then
    plasma-apply-desktoptheme breeze-light >/dev/null 2>&1
    plasma-apply-desktoptheme breeze-dark  >/dev/null 2>&1
else
    plasma-apply-desktoptheme breeze-dark  >/dev/null 2>&1
    plasma-apply-desktoptheme breeze-light >/dev/null 2>&1
    plasma-apply-desktoptheme default      >/dev/null 2>&1
fi

rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

echo -e "\033[1;32m✅ Панель возвращена к системному виду\033[0m"
