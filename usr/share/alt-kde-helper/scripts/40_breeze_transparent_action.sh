#!/bin/bash
# 40_breeze_transparent_action.sh — прозрачная панель для тем Breeze.
#
# Делает «тонкую» домашнюю копию активной темы Breeze, в которой
# переопределены только фоны (панель, меню, подсказки) — с меньшей
# непрозрачностью. Остальные файлы Plasma берёт из системной темы.
#   default     -> 6 SVG-фонов
#   breeze-dark -> 6 SVG-фонов + metadata.json ссылкой на системный
# Затем перечитывает тему (смена тем Breeze без перезапуска плазмы).
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mПрозрачная панель Breeze\033[0m"
echo -e "\033[1;36m========================================\033[0m"

STATE_DIR="$HOME/.config/alt-kde-helper/state.d"
mkdir -p "$STATE_DIR"
FLAG_FILE="$STATE_DIR/$(basename "$0")"

# Настройки
OPACITY_LIGHT="0.7"   # светлая тема (default)
OPACITY_DARK="0.65"    # тёмная тема (breeze-dark)
SYS_THEME_DIR="${SYS_THEME_DIR:-/usr/share/plasma/desktoptheme}"
USER_THEME_DIR="$HOME/.local/share/plasma/desktoptheme"
SRC_SVG="$SYS_THEME_DIR/default"

# Наши файлы фона (относительные пути)
FILES="widgets/panel-background dialogs/background widgets/tooltip \
translucent/widgets/panel-background translucent/dialogs/background translucent/widgets/tooltip"

# --- Активная тема Plasma ---
THEME="$(kreadconfig6 --file plasmarc --group Theme --key name 2>/dev/null)"
[ -z "$THEME" ] && THEME="default"

echo -e "\033[1;33m→ Активная тема: $THEME\033[0m"

case "$THEME" in
    default|breeze-dark) ;;
    *)
        echo -e "\033[1;33m⚠ Тема «$THEME» не из семейства Breeze — не изменяю её.\033[0m"
        rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
        exit 0
        ;;
esac

DEST="$USER_THEME_DIR/$THEME"

# Непрозрачность фона — своя для светлой и тёмной темы
if [ "$THEME" = "breeze-dark" ]; then
    OPACITY="$OPACITY_DARK"
else
    OPACITY="$OPACITY_LIGHT"
fi

# --- Проверка: не затрём ли чужую тему ---
# Разрешаем менять только отсутствующий каталог или нашу «тонкую» тему
# (набор файлов которой — не более наших шести + metadata.json).
if [ -d "$DEST" ]; then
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
        echo -e "\033[1;31m❌ В домашней теме «$THEME» есть посторонние файлы ($extra).\033[0m"
        echo -e "\033[1;33m   Похоже, это ваша собственная тема — не трогаю её.\033[0m"
        rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
        exit 0
    fi
fi

# --- Сборка темы ---
echo -e "\033[1;33m→ Сборка прозрачной темы $THEME...\033[0m"
rm -rf "$DEST"
mkdir -p "$DEST"

for f in $FILES; do
    src="$SRC_SVG/$f.svgz"
    if [ ! -f "$src" ]; then
        echo -e "\033[1;31m❌ Нет исходного файла: $src\033[0m"
        exit 1
    fi
    mkdir -p "$DEST/$(dirname "$f")"
    zcat "$src" | sed "s/opacity:0\.85/opacity:${OPACITY}/g" | gzip -n > "$DEST/$f.svgz"
done

# Для тёмной темы нужен metadata.json (иначе палитра панели не применяется).
# Ссылка на системный — работает (проверено на Plasma 6).
if [ "$THEME" = "breeze-dark" ]; then
    ln -sf "$SYS_THEME_DIR/breeze-dark/metadata.json" "$DEST/metadata.json"
fi

echo -e "\033[1;32m✓ Тема собрана (непрозрачность фона $OPACITY)\033[0m"

# --- Флаг успешного применения ---
touch "$FLAG_FILE"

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

echo -e "\033[1;32m✅ Панель сделана прозрачной\033[0m"
