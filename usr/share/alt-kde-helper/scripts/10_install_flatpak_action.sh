#!/bin/bash
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mУстановка Flatpak и репозитория Flathub\033[0m"
echo -e "\033[1;36m========================================\033[0m"

STATE_DIR="$HOME/.config/alt-kde-helper/state.d"
mkdir -p "$STATE_DIR"

FLAG_FILE="$STATE_DIR/$(basename "$0")"

# Удаляем старый флаг
rm -f "$FLAG_FILE"

# --- Индикация загрузки метаданных ----------------------------------------
# flatpak update --appstream прогресс не выводит вовсе, поэтому считаем рост
# каталогов, куда он складывает данные, и показываем «Скачано: ~N МБ».
_appstream_dl_mb() {
    local total=0 s d
    for d in /var/lib/flatpak/repo/tmp \
             /var/lib/flatpak/appstream \
             "${XDG_DATA_HOME:-$HOME/.local/share}/flatpak/repo/tmp" \
             "${XDG_DATA_HOME:-$HOME/.local/share}/flatpak/appstream"; do
        [ -e "$d" ] || continue
        s=$(du -sb "$d" 2>/dev/null | cut -f1)
        total=$(( total + ${s:-0} ))
    done
    echo $(( total / 1048576 ))
}

_appstream_update() {
    local base mon rc
    base=$(_appstream_dl_mb)
    (
        local m=0 cur dl
        while true; do
            cur=$(_appstream_dl_mb)
            dl=$(( cur - base )); [ "$dl" -lt 0 ] && dl=0
            [ "$dl" -gt "$m" ] && m=$dl
            printf "\r\033[K   Скачано: ~%d МБ" "$m"
            sleep 1
        done
    ) & mon=$!
    flatpak update --appstream -y
    rc=$?
    kill "$mon" 2>/dev/null
    wait "$mon" 2>/dev/null
    printf "\r\033[K"
    return $rc
}
# --------------------------------------------------------------------------

# Проверка, установлены ли пакеты flatpak
if ! rpm -q flatpak flatpak-repo-flathub firsttime-flatpak-mask-openh264 flatpak-kcm plasma-discover-flatpak &>/dev/null; then
    echo -e "\033[1;33m→ Пакеты flatpak не установлены, или установлены не все. Установка...\033[0m"

    echo -e "\033[1;33m→ Обновление списка пакетов...\033[0m"
    if ! "$AKH_SCRIPTS_DIR/apt-get_update.sh"; then
        echo -e "\033[1;31m❌ Ошибка: не удалось обновить список пакетов\033[0m"
        exit 1
    fi

    echo -e "\033[1;33m→ Установка flatpak, flatpak-repo-flathub, firsttime-flatpak-mask-openh264, flatpak-kcm, plasma-discover-flatpak...\033[0m"
    akhdo apt-get install -y flatpak flatpak-repo-flathub firsttime-flatpak-mask-openh264 flatpak-kcm plasma-discover-flatpak
    if [ $? -ne 0 ]; then
        echo -e "\033[1;31m❌ Ошибка: не удалось установить пакеты flatpak\033[0m"
        exit 1
    fi

    echo -e "\033[1;32m✅ Пакеты flatpak успешно установлены\033[0m"
else
    echo -e "\033[1;33m→ Пакеты flatpak уже установлены\033[0m"
fi

# Обновляем метаданные репозитория Flathub
echo -e "\033[1;33m→ Обновление метаданных Flathub...\033[0m"
if _appstream_update; then
    echo -e "\033[1;32m✓ Метаданные Flathub обновлены\033[0m"
else
    echo -e "\033[1;33m⚠ Не удалось обновить метаданные Flathub (не критично, обновятся позже)\033[0m"
fi

# Создаём флаг успешной установки
touch "$FLAG_FILE"
echo -e "\033[1;32m✓ Флаг установки создан\033[0m"

# Удаляем себя из очереди
rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

echo -e "\033[1;32m✅ Установка flatpak завершена\033[0m"
