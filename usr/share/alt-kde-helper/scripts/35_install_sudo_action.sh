#!/bin/bash
sleep 1
# 35_install_sudo_action.sh - установка пакета sudo

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mУстановка пакета sudo\033[0m"
echo -e "\033[1;36m========================================\033[0m"

# Пакет уже установлен — делать нечего
if rpm -q sudo >/dev/null 2>&1; then
    echo -e "\033[1;33m⚠ Пакет sudo уже установлен\033[0m"
    rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
    exit 0
fi

echo -e "\033[1;33m→ Обновление списка пакетов...\033[0m"
if ! "$AKH_SCRIPTS_DIR/apt-get_update.sh"; then
    echo -e "\033[1;31m❌ Ошибка: не удалось обновить список пакетов\033[0m"
    exit 1
fi

echo -e "\033[1;33m→ Установка пакета sudo...\033[0m"
akhdo apt-get install -y sudo
if [ $? -ne 0 ]; then
    echo -e "\033[1;31m❌ Ошибка: не удалось установить пакет sudo\033[0m"
    exit 1
fi

# Проверяем, что пакет действительно встал
if ! rpm -q sudo >/dev/null 2>&1; then
    echo -e "\033[1;31m❌ Ошибка: пакет sudo не установился\033[0m"
    exit 1
fi

rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

echo -e "\033[1;32m✅ Пакет sudo установлен\033[0m"
