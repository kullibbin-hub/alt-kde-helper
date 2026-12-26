#!/bin/bash
# 40_breeze_transparent_rollback.sh — откат прозрачной панели Breeze.
#
# Удаляет «тонкие» домашние копии ОБЕИХ тем Breeze (default и breeze-dark),
# созданные скриптом 40 (action), возвращая системные фоны.
# Перечитывает активную тему без перезапуска плазмы.


echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mОткат: прозрачная панель Breeze\033[0m"
echo -e "\033[1;36m========================================\033[0m"

STATE_DIR="$HOME/.config/alt-kde-helper/state.d"
USER_THEME_DIR="$HOME/.local/share/plasma/desktoptheme"

# Наши файлы фона (относительные пути)
FILES="widgets/panel-background.svgz dialogs/background.svgz widgets/tooltip.svgz \
translucent/widgets/panel-background.svgz translucent/dialogs/background.svgz \
translucent/widgets/tooltip.svgz"

# --- Активная тема (нужна только для перечитывания Plasma в конце) ---
THEME="$(kreadconfig6 --file plasmarc --group Theme --key name 2>/dev/null)"
[ -z "$THEME" ] && THEME="default"
echo -e "\033[1;33m→ Активная тема: $THEME\033[0m"

# --- Функция отката одной темы ---
rollback_theme() {
    local theme="$1"
    local dest="$USER_THEME_DIR/$theme"

    if [ ! -d "$dest" ]; then
        echo -e "\033[1;33m→ Тема «$theme»: домашней копии нет — пропускаю.\033[0m"
        return 0
    fi

    # Защита: откатываем только нашу «тонкую» тему
    # (не более наших файлов + metadata.json).
    local extra=0
    while IFS= read -r -d '' f; do
        local rel="${f#"$dest"/}"
        case "$rel" in
            widgets/panel-background.svgz|dialogs/background.svgz|widgets/tooltip.svgz|\
            translucent/widgets/panel-background.svgz|translucent/dialogs/background.svgz|\
            translucent/widgets/tooltip.svgz|metadata.json) ;;
            *) extra=$((extra+1)) ;;
        esac
    done < <(find "$dest" -type f -print0)
    if [ "$extra" -gt 0 ]; then
        echo -e "\033[1;33m⚠ Тема «$theme»: есть посторонние файлы ($extra) — не наша тема, не трогаю.\033[0m"
        return 0
    fi

    # Удаляем только НАШИ файлы; каталог убираем, если он опустел
    local removed=0 f
    for f in $FILES; do
        if [ -e "$dest/$f" ]; then
            rm -f "$dest/$f"
            removed=$((removed+1))
        fi
    done

    # metadata.json — только если это наша ссылка
    if [ -L "$dest/metadata.json" ]; then
        rm -f "$dest/metadata.json"
    fi

    # Удаляем пустые каталоги (снизу вверх); сам dest — если пуст
    find "$dest" -depth -type d -empty -delete 2>/dev/null
    [ -d "$dest" ] && rmdir "$dest" 2>/dev/null

    echo -e "\033[1;32m✓ Тема «$theme»: удалено файлов фона: $removed\033[0m"
    return 0
}

# --- Откат ОБЕИХ тем ---
rollback_theme "default"
rollback_theme "breeze-dark"

# --- Снять флаг ---
rm -f "$STATE_DIR/40_breeze_transparent_action.sh"

# --- Перечитывание активной темы без перезапуска плазмы ---
# Только если активна тема семейства Breeze: иную тему не трогаем.
# Смена на собственную тему сама не перерисовывает — нужен промежуточный шаг.
# Последовательности подобраны по факту:
#   тёмная  -> breeze-light -> breeze-dark
#   светлая -> breeze-dark -> breeze-light -> default
case "$THEME" in
    default|breeze-dark)
        echo -e "\033[1;33m→ Применение темы $THEME...\033[0m"
        if [ "$THEME" = "breeze-dark" ]; then
            plasma-apply-desktoptheme breeze-light >/dev/null 2>&1
            plasma-apply-desktoptheme breeze-dark  >/dev/null 2>&1
        else
            plasma-apply-desktoptheme breeze-dark  >/dev/null 2>&1
            plasma-apply-desktoptheme breeze-light >/dev/null 2>&1
            plasma-apply-desktoptheme default      >/dev/null 2>&1
        fi
        ;;
esac

rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

echo -e "\033[1;32m✅ Панель возвращена к системному виду\033[0m"
