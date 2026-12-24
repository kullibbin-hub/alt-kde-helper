#!/bin/bash
# 40_breeze_transparent_action.sh — прозрачная панель для тем Breeze.
#
# Делает «тонкую» домашнюю копию ОБЕИХ тем Breeze (default и breeze-dark),
# в которых переопределены только фоны (панель, меню, подсказки) — с меньшей
# непрозрачностью. Остальные файлы Plasma берёт из системной темы.
# Затем перечитывает активную тему (смена тем Breeze без перезапуска плазмы).
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mПрозрачная панель Breeze\033[0m"
echo -e "\033[1;36m========================================\033[0m"

STATE_DIR="$HOME/.config/alt-kde-helper/state.d"
mkdir -p "$STATE_DIR"
FLAG_FILE="$STATE_DIR/$(basename "$0")"

# Настройки
OPACITY_LIGHT="0.7"   # светлая тема (default)
OPACITY_DARK="0.65"   # тёмная тема (breeze-dark)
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

# --- Функция сборки «тонкой» темы ---
build_theme() {
    local theme="$1"
    local opacity="$2"
    local dest="$USER_THEME_DIR/$theme"

    # metadata.json — строго из каталога собственной темы, без фолбэков
    local meta_src="$SYS_THEME_DIR/$theme/metadata.json"
    if [ ! -f "$meta_src" ]; then
        echo -e "\033[1;31m❌ Нет metadata.json для темы «$theme»: $meta_src\033[0m"
        return 1
    fi

    # Проверка: не затрём ли чужую тему
    if [ -d "$dest" ]; then
        local extra=0
        while IFS= read -r -d '' f; do
            local rel="${f#"$dest"/}"
            case "$rel" in
                widgets/panel-background.svgz|dialogs/background.svgz|widgets/tooltip.svgz|\
                translucent/widgets/panel-background.svgz|translucent/dialogs/background.svgz|translucent/widgets/tooltip.svgz|metadata.json) ;;
                *) extra=$((extra+1)) ;;
            esac
        done < <(find "$dest" -type f -print0)
        if [ "$extra" -gt 0 ]; then
            echo -e "\033[1;31m❌ В домашней теме «$theme» есть посторонние файлы ($extra).\033[0m"
            echo -e "\033[1;33m   Похоже, это ваша собственная тема — не трогаю её.\033[0m"
            return 1
        fi
    fi

    echo -e "\033[1;33m→ Сборка прозрачной темы $theme (opacity $opacity)...\033[0m"
    rm -rf "$dest"
    mkdir -p "$dest"

    local f
    for f in $FILES; do
        local src="$SRC_SVG/$f.svgz"
        if [ ! -f "$src" ]; then
            echo -e "\033[1;31m❌ Нет исходного файла: $src\033[0m"
            return 1
        fi
        mkdir -p "$dest/$(dirname "$f")"
        zcat "$src" | sed "s/opacity:0\.85/opacity:${opacity}/g" | gzip -n > "$dest/$f.svgz"
    done

    # metadata.json — ссылка на metadata.json собственной темы
    ln -sf "$meta_src" "$dest/metadata.json"

    echo -e "\033[1;32m✓ Тема $theme собрана (непрозрачность фона $opacity)\033[0m"
    return 0
}

# --- Сборка ОБЕИХ тем ---
build_theme "default"     "$OPACITY_LIGHT" || exit 1
build_theme "breeze-dark" "$OPACITY_DARK"  || exit 1

# --- Флаг успешного применения ---
touch "$FLAG_FILE"

# --- Перечитывание темы без перезапуска плазмы ---
# Смена на собственную тему сама не перерисовывает — нужен промежуточный шаг.
# Последовательности подобраны по факту:
#   тёмная  -> breeze-light -> breeze-dark
#   светлая -> breeze-dark -> breeze-light -> default
echo -e "\033[1;33m→ Применение темы $THEME...\033[0m"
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
