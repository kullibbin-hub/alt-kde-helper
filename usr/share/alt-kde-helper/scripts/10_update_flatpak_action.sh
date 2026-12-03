#!/bin/bash
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mОбновление Flatpak\033[0m"
echo -e "\033[1;36m========================================\033[0m"

if ! rpm -q flatpak &>/dev/null; then
    echo -e "\033[1;33m⚠ Flatpak не установлен — обновление пропущено\033[0m"
    rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
    exit 0
fi

# --- Индикация загрузки метаданных ----------------------------------------
# flatpak update --appstream прогресс не выводит вовсе, поэтому считаем рост
# каталогов, куда он складывает данные, и показываем «Скачано: ~N МБ».
_metainfo_dl_mb() {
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

_metainfo_update() {
    local base mon rc
    base=$(_metainfo_dl_mb)
    (
        local m=0 cur dl
        while true; do
            cur=$(_metainfo_dl_mb)
            dl=$(( cur - base )); [ "$dl" -lt 0 ] && dl=0
            [ "$dl" -gt "$m" ] && m=$dl
            printf "\r\033[K   Скачано: ~%d МБ" "$m"
            sleep 1
        done
    ) & mon=$!
    timeout 300 flatpak update --appstream
    rc=$?
    kill "$mon" 2>/dev/null
    wait "$mon" 2>/dev/null
    printf "\r\033[K"
    return $rc
}
# --------------------------------------------------------------------------

ERROR=0

echo -e "\033[1;33m→ Скачиваются метаданные пакетов, подождите немного (таймаут 5 мин.)...\033[0m"
if _metainfo_update; then
    echo -e "\033[1;32m✓ Списки репозиториев Flatpak обновлены\033[0m"
else
    echo -e "\033[1;31m❌ Не удалось обновить списки репозиториев Flatpak.\033[0m"
    echo -e "\033[1;33mСкорость интернета слишком низкая, либо текущее зеркало Flathub недоступно.\033[0m"
    echo -e "\033[1;33mПопробуйте изменить зеркало Flathub во вкладке «Обслуживание».\033[0m"
    kdialog --title "Обновление Flatpak" --error \
        "Не удалось обновить списки репозиториев Flatpak.\n\nСкорость интернета слишком низкая, либо текущее зеркало Flathub недоступно.\n\nПопробуйте изменить зеркало Flathub во вкладке «Обслуживание»."
    ERROR=1
fi

# Без метаданных обновлять приложения нельзя: если они не скачались за 5 минут,
# то и приложения будут скачиваться неоправданно долго.
if [ $ERROR -eq 0 ]; then
    # У flatpak update есть собственный прогресс-бар, поэтому здесь он не нужен.
    echo -e "\033[1;33m→ Обновление Flatpak-приложений...\033[0m"
    flatpak update -y
    if [ $? -ne 0 ]; then
        echo -e "\033[1;31m❌ Ошибка: не удалось обновить Flatpak-приложения\033[0m"
        ERROR=1
    else
        echo -e "\033[1;32m✓ Flatpak-приложения обновлены\033[0m"
    fi
else
    echo -e "\033[1;33m⚠ Обновление приложений пропущено из-за недоступности репозитория.\033[0m"
fi

# Если ошибок не было - удаляем себя из очереди
if [ $ERROR -eq 0 ]; then
    rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
    echo -e "\033[1;32m✅ Обновление Flatpak успешно завершено\033[0m"
else
    echo -e "\033[1;33m⚠ Были ошибки, скрипт останется в очереди для повторной попытки\033[0m"
fi
