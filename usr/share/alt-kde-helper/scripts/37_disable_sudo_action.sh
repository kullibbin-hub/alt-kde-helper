#!/bin/bash
sleep 1
# 37_disable_sudo_action.sh - отключение доступа к sudo для группы wheel

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mОтключение sudo (доступ для группы wheel)\033[0m"
echo -e "\033[1;36m========================================\033[0m"

# Отключать нечего, если пакет не установлен
if ! rpm -q sudo >/dev/null 2>&1; then
    echo -e "\033[1;33m⚠ Пакет sudo не установлен, отключение не требуется\033[0m"
    rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
    exit 0
fi

echo -e "\033[1;33m→ Отключение sudo для группы wheel...\033[0m"
akhdo control sudowheel disabled
if [ $? -ne 0 ]; then
    echo -e "\033[1;31m❌ Ошибка: не удалось отключить sudo для группы wheel\033[0m"
    exit 1
fi

rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

echo -e "\033[1;32m✅ sudo отключён для группы wheel\033[0m"
