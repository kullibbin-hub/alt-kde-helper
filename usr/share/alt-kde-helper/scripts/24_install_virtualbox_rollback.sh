#!/bin/bash
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mУдаление VirtualBox\033[0m"
echo -e "\033[1;36m========================================\033[0m"

# Остановка сервиса
echo -e "\033[1;33m→ Остановка сервиса VirtualBox...\033[0m"
akhdo systemctl stop virtualbox.service 2>/dev/null
akhdo systemctl disable virtualbox.service 2>/dev/null

# Выгрузка модулей ядра
echo -e "\033[1;33m→ Выгрузка модулей ядра...\033[0m"
akhdo modprobe -r vboxdrv vboxnetadp vboxnetflt vboxpci 2>/dev/null

# Удаление VirtualBox
echo -e "\033[1;33m→ Удаление VirtualBox...\033[0m"
VB_PKGS=""
for p in virtualbox virtualbox-common virtualbox-extpack; do
    rpm -q "$p" >/dev/null 2>&1 && VB_PKGS="$VB_PKGS $p"
done
if [ -n "$VB_PKGS" ]; then
    akhdo apt-get remove -y $VB_PKGS
else
    echo -e "\033[1;33m   Пакеты VirtualBox не найдены — пропуск.\033[0m"
fi

# Удаление модулей ядра, если остались
echo -e "\033[1;33m→ Удаление модулей ядра...\033[0m"
akhdo rpm -e $(rpm -qa | grep "kernel-modules-virtualbox") 2>/dev/null

# Удаление чёрного списка KVM
if [ -f /etc/modprobe.d/blacklist-kvm-for-virtualbox.conf ]; then
    echo -e "\033[1;33m→ Удаление чёрного списка KVM...\033[0m"
    akhdo rm -f /etc/modprobe.d/blacklist-kvm-for-virtualbox.conf
fi

rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

echo -e "\033[1;32m========================================\033[0m"
echo -e "\033[1;32m✅ Удаление VirtualBox завершено!\033[0m"
echo -e "\033[1;32m========================================\033[0m"
echo -e "\033[1;33m→ Для полной очистки рекомендуется перезагрузить систему.\033[0m"
