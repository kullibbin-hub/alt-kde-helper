#!/bin/bash
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mПодключение самого быстрого зеркала\033[0m"
echo -e "\033[1;36m========================================\033[0m"

echo -e "\033[1;33m→ Проверка наличия eepm...\033[0m"

if ! command -v epm &> /dev/null; then
    echo -e "\033[1;33m→ eepm не установлен. Установка...\033[0m"

    echo -e "\033[1;33m→ Обновление списка пакетов...\033[0m"
    if ! "$AKH_SCRIPTS_DIR/apt-get_update.sh"; then
        echo -e "\033[1;31m❌ Ошибка: не удалось обновить список пакетов\033[0m"
        exit 1
    fi

    akhdo apt-get install -y eepm
    if [ $? -ne 0 ]; then
        echo -e "\033[1;31m❌ Ошибка: не удалось установить eepm\033[0m"
        echo -e "\033[1;33m→ Быстрое зеркало не прошло проверку, возвращаем стандартное зеркало\033[0m"
        bash "$AKH_SCRIPTS_DIR/04_repo_p11_action.sh"
        rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
        exit 0
    fi
else
    echo -e "\033[1;32m✓ eepm уже установлен\033[0m"
fi

echo -e "\033[1;33m→ Проверка наличия fzf (нужен для выбора зеркала)...\033[0m"

if rpm -q fzf &>/dev/null; then
    echo -e "\033[1;32m✓ fzf уже установлен\033[0m"
else
    echo -e "\033[1;33m→ fzf не установлен. Установка...\033[0m"

    echo -e "\033[1;33m→ Обновление списка пакетов...\033[0m"
    if ! "$AKH_SCRIPTS_DIR/apt-get_update.sh"; then
        echo -e "\033[1;31m❌ Ошибка: не удалось обновить список пакетов\033[0m"
        exit 1
    fi

    akhdo apt-get install -y fzf
    if [ $? -ne 0 ]; then
        echo -e "\033[1;31m❌ Ошибка: не удалось установить fzf\033[0m"
        exit 1
    fi

    echo -e "\033[1;32m✅ fzf успешно установлен\033[0m"
fi

CURRENT_MIRROR=$(grep -hE '^[[:space:]]*(rpm|deb)' /etc/apt/sources.list /etc/apt/sources.list.d/*.list 2>/dev/null | grep -oE 'https?://[^ ]+' | sort -u)

echo -e "\033[1;33m→ Текущее зеркало:\033[0m"
echo -e "\033[1;37m${CURRENT_MIRROR:-не определено}\033[0m"
echo ""

echo -e "\033[1;33m→ Поиск и подключение самого быстрого зеркала...\033[0m"
echo -e "\033[1;36mБудут проверены зеркала репозитория на скорость и доступность.\033[0m"
echo -e "\033[1;36mПосле тестирования список зеркал будет выведен ещё раз — отсортированный по скорости.\033[0m"
echo -e "\033[1;36mВ этом втором списке выберите мышью нужное зеркало — двойной клик по строке, или выделите и нажмите Enter.\033[0m"

akhdo epm repo mirrors speedtest

if [ $? -ne 0 ]; then
    echo -e "\033[1;31m❌ Ошибка: не удалось настроить быстрое зеркало\033[0m"
    echo -e "\033[1;33m→ Быстрое зеркало не прошло проверку, возвращаем стандартное зеркало\033[0m"
    bash "$AKH_SCRIPTS_DIR/04_repo_p11_action.sh"
    rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
    exit 0
fi

STATE_DIR="$HOME/.config/alt-kde-helper/state.d"
mkdir -p "$STATE_DIR"

# Создаём флаг текущего скрипта
touch "$STATE_DIR/02_repo_fast_mirror_action.sh"

# Удаляем флаги других зеркал
rm -f "$STATE_DIR/03_repo_yandex_action.sh"
rm -f "$STATE_DIR/04_repo_p11_action.sh"

echo -e "\033[1;33m→ Обновление списка пакетов для проверки зеркала...\033[0m"
akhdo apt-get update

if [ $? -ne 0 ]; then
    echo -e "\033[1;31m❌ Ошибка: зеркало не работает или проблемы с соединением\033[0m"
    echo -e "\033[1;33m→ Быстрое зеркало не прошло проверку, возвращаем стандартное зеркало\033[0m"
    bash "$AKH_SCRIPTS_DIR/04_repo_p11_action.sh"
    rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
    exit 0
fi

rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

NEW_MIRROR=$(grep -hE '^[[:space:]]*(rpm|deb)' /etc/apt/sources.list /etc/apt/sources.list.d/*.list 2>/dev/null | grep -oE 'https?://[^ ]+' | sort -u)

echo -e "\033[1;32m✅ Подключено и проверено зеркало:\033[0m"
echo -e "\033[1;37m${NEW_MIRROR:-не определено}\033[0m"
