#!/bin/bash
sleep 1
# 38_remove_sudo_action.sh - отключение sudo и удаление пакета

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mУдаление пакета sudo\033[0m"
echo -e "\033[1;36m========================================\033[0m"

if ! rpm -q sudo >/dev/null 2>&1; then
    echo -e "\033[1;33m⚠ Пакет sudo не установлен\033[0m"
    rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
    exit 0
fi

# Сначала отключаем доступ для wheel, иначе удаление пакета
# может потянуть за собой зависимые пакеты
echo -e "\033[1;33m→ Отключение sudo для группы wheel...\033[0m"
akhdo control sudowheel disabled || true

echo -e "\033[1;33m→ Удаление пакета sudo...\033[0m"
akhdo apt-get remove -y sudo
if [ $? -ne 0 ]; then
    echo -e "\033[1;31m❌ Ошибка: не удалось удалить пакет sudo\033[0m"
    exit 1
fi

if rpm -q sudo >/dev/null 2>&1; then
    echo -e "\033[1;31m❌ Ошибка: пакет sudo остался в системе\033[0m"
    exit 1
fi

rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

echo -e "\033[1;32m✅ Пакет sudo удалён\033[0m"
