#!/bin/bash
sleep 1
# 36_enable_sudo_action.sh - включение доступа к sudo для группы wheel

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mНастройка sudo (доступ для группы wheel)\033[0m"
echo -e "\033[1;36m========================================\033[0m"

# Настраивать нечего, если пакет не установлен
if ! rpm -q sudo >/dev/null 2>&1; then
    echo -e "\033[1;31m❌ Ошибка: пакет sudo не установлен\033[0m"
    exit 1
fi

echo -e "\033[1;33m→ Включение sudo для группы wheel...\033[0m"
akhdo control sudowheel enabled
if [ $? -ne 0 ]; then
    echo -e "\033[1;31m❌ Ошибка: не удалось включить sudo для группы wheel\033[0m"
    exit 1
fi

rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

echo -e "\033[1;32m✅ sudo включён для группы wheel\033[0m"
