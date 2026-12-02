#!/bin/bash

C_RED='\033[1;31m'
C_GREEN='\033[1;32m'
C_YELLOW='\033[1;33m'
C_CYAN='\033[1;36m'
C_RESET='\033[0m'

echo -e "${C_CYAN}========================================${C_RESET}"
echo -e "${C_CYAN}Установка Flatpak и репозитория Flathub${C_RESET}"
echo -e "${C_CYAN}========================================${C_RESET}"

STATE_DIR="$HOME/.config/alt-kde-helper/state.d"
mkdir -p "$STATE_DIR"

FLAG_FILE="$STATE_DIR/10_install_flatpak_action.sh"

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
    echo -e "${C_YELLOW}→ Пакеты flatpak не установлены, или установлены не все. Установка...${C_RESET}"

    echo -e "${C_YELLOW}→ Обновление списка пакетов...${C_RESET}"
    akhdo apt-get update
    if [ $? -ne 0 ]; then
        echo ""
        echo -e "${C_RED}❌ Не удалось установить Flatpak. Действие не будет применено.${C_RESET}"
        echo -e "${C_YELLOW}Нажмите любую клавишу для выхода...${C_RESET}"
        read -n1
        exit 1
    fi

    echo -e "${C_YELLOW}→ Установка flatpak, flatpak-repo-flathub, firsttime-flatpak-mask-openh264, flatpak-kcm, plasma-discover-flatpak...${C_RESET}"
    akhdo apt-get install -y flatpak flatpak-repo-flathub firsttime-flatpak-mask-openh264 flatpak-kcm plasma-discover-flatpak
    if [ $? -ne 0 ]; then
        echo ""
        echo -e "${C_RED}❌ Не удалось установить Flatpak. Действие не будет применено.${C_RESET}"
        echo -e "${C_YELLOW}Нажмите любую клавишу для выхода...${C_RESET}"
        read -n1
        exit 1
    fi

    echo -e "${C_GREEN}✓ Пакеты flatpak успешно установлены${C_RESET}"
else
    echo -e "${C_YELLOW}→ Пакеты flatpak уже установлены${C_RESET}"
fi

# Обновляем метаданные репозитория Flathub
echo -e "${C_YELLOW}→ Обновление метаданных Flathub...${C_RESET}"
if _appstream_update; then
    echo -e "${C_GREEN}✓ Метаданные Flathub обновлены${C_RESET}"
else
    echo -e "${C_YELLOW}⚠ Не удалось обновить метаданные Flathub (не критично, обновятся позже)${C_RESET}"
fi

# Создаём флаг успешной установки
touch "$FLAG_FILE"
echo -e "${C_GREEN}✓ Флаг установки создан${C_RESET}"

echo ""
echo -e "${C_GREEN}✅ Установка Flatpak завершена${C_RESET}"
echo ""
echo -e "${C_YELLOW}Нажмите любую клавишу для выхода...${C_RESET}"
read -n1
exit 0
