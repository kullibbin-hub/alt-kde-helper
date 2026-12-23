#!/bin/bash
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mУстановка VirtualBox и дополнений\033[0m"
echo -e "\033[1;36m========================================\033[0m"

# ============================================================
# ШАГ 1: Проверяем flavour ядра, пишем в echo
# ============================================================
CURRENT_KERNEL_FLAVOUR=$(uname -r | cut -d '.' -f1,2)
echo -e "\033[1;33m→ Текущий flavour ядра: $CURRENT_KERNEL_FLAVOUR\033[0m"

# ============================================================
# ШАГ 2: Обновление списков пакетов (один раз за операцию)
# ============================================================
echo -e "\033[1;33m→ Обновление базы данных пакетов...\033[0m"
if ! "$AKH_SCRIPTS_DIR/apt-get_update.sh"; then
    echo -e "\033[1;31m❌ Ошибка: не удалось обновить кэш APT\033[0m"
    exit 1
fi

# ============================================================
# ШАГ 3: Проверяем наличие epm, устанавливаем если нет
# ============================================================
if ! command -v epm &>/dev/null; then
    echo -e "\033[1;33m→ Утилита eepm не найдена. Установка...\033[0m"
    if ! akhdo apt-get install -y eepm; then
        echo -e "\033[1;31m❌ Ошибка: не удалось установить eepm\033[0m"
        kdialog --title "Ошибка" --error "Не удалось установить eepm."
        rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
        exit 1
    fi
    echo -e "\033[1;32m✓ eepm успешно установлен.\033[0m"
fi

# ============================================================
# ШАГ 4: Проверка, установлен ли VirtualBox
# ============================================================
if rpm -q virtualbox &>/dev/null; then
    echo -e "\033[1;33m→ VirtualBox уже установлен. Проверка модуля...\033[0m"

    # Проверяем, установлен ли модуль для текущего ядра
    if rpm -q "kernel-modules-virtualbox-$CURRENT_KERNEL_FLAVOUR" &>/dev/null; then
        echo -e "\033[1;32m✓ Модуль VirtualBox для ядра $CURRENT_KERNEL_FLAVOUR уже установлен\033[0m"
    else
        echo -e "\033[1;33m→ Модуль VirtualBox для ядра $CURRENT_KERNEL_FLAVOUR не установлен\033[0m"

        # Проверяем наличие модуля в репозитории
        if apt-cache search --names-only "^kernel-modules-virtualbox-$CURRENT_KERNEL_FLAVOUR" | grep -q "kernel-modules-virtualbox-$CURRENT_KERNEL_FLAVOUR"; then
            echo -e "\033[1;33m→ Установка модуля для ядра $CURRENT_KERNEL_FLAVOUR...\033[0m"
            akhdo apt-get install -y "kernel-modules-virtualbox-$CURRENT_KERNEL_FLAVOUR"
            echo -e "\033[1;32m✓ Модуль установлен\033[0m"
        else
            echo -e "\033[1;31m❌ Модуль VirtualBox для ядра $CURRENT_KERNEL_FLAVOUR не найден в репозитории\033[0m"
            echo -e "\033[1;33m→ VirtualBox может не работать. Требуется:\033[0m"
            echo -e "\033[1;33m  1. Обновить ядро (через пункт 'Обновление ядра и модулей')\033[0m"
            echo -e "\033[1;33m  2. Дождаться появления модуля в репозитории\033[0m"

            kdialog --title "Модуль VirtualBox не найден" \
                    --warningcontinuecancel "Модуль VirtualBox для ядра $CURRENT_KERNEL_FLAVOUR не найден.\n\nОбновите ядро через пункт 'Обновление ядра и модулей' или дождитесь появления модуля в репозитории.\n\nПродолжить без модуля (VirtualBox не будет работать)?"
            if [ $? -ne 0 ]; then
                rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
                exit 0
            fi
        fi
    fi
else
    # VirtualBox не установлен — проверяем модуль перед установкой
    echo -e "\033[1;33m→ VirtualBox не установлен. Проверка модуля для ядра $CURRENT_KERNEL_FLAVOUR...\033[0m"

    if apt-cache search --names-only "^kernel-modules-virtualbox-$CURRENT_KERNEL_FLAVOUR" | grep -q "kernel-modules-virtualbox-$CURRENT_KERNEL_FLAVOUR"; then
        echo -e "\033[1;32m✓ Модуль найден. Установка VirtualBox...\033[0m"

        # ============================================================
        # ШАГ 5: Установка VirtualBox через epm play
        # ============================================================
        echo -e "\033[1;33m→ Установка VirtualBox через epm...\033[0m"
        akhdo epm play -y virtualbox
        if [ $? -ne 0 ]; then
            echo -e "\033[1;31m❌ Ошибка: не удалось установить VirtualBox\033[0m"
            kdialog --title "Ошибка установки" \
                    --error "Не удалось установить VirtualBox.\n\nПодробности смотрите в терминале."
            rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
            exit 1
        fi

        kbuildsycoca6 --noincremental 2>/dev/null || true

        # Проверяем, что модуль ядра на месте
        if ! rpm -q "kernel-modules-virtualbox-$CURRENT_KERNEL_FLAVOUR" &>/dev/null; then
            echo -e "\033[1;33m→ Модуль не установился автоматически. Установка вручную...\033[0m"
            akhdo apt-get install -y "kernel-modules-virtualbox-$CURRENT_KERNEL_FLAVOUR"
        fi

        if ! rpm -q virtualbox &>/dev/null; then
            echo -e "\033[1;31m❌ Ошибка: пакет virtualbox не установился\033[0m"
            rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
            exit 1
        fi
        echo -e "\033[1;32m✓ Модуль VirtualBox для ядра $CURRENT_KERNEL_FLAVOUR установлен\033[0m"
    else
        echo -e "\033[1;31m❌ Модуль VirtualBox для ядра $CURRENT_KERNEL_FLAVOUR не найден\033[0m"
        echo -e "\033[1;33m→ Установка VirtualBox невозможна. Требуется обновить ядро.\033[0m"
        kdialog --title "Установка VirtualBox невозможна" \
                --error "Модуль VirtualBox для ядра $CURRENT_KERNEL_FLAVOUR не найден в репозитории.\n\nУстановка VirtualBox невозможна.\n\nОбновите ядро через пункт 'Обновление ядра и модулей'."
        rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
        exit 1
    fi
fi

# ============================================================
# Дополнительно: Добавление пользователя в группу vboxusers
# ============================================================
echo -e "\033[1;33m→ Добавление пользователя в группу vboxusers...\033[0m"
akhdo usermod -aG vboxusers "$(whoami)"
echo -e "\033[1;32m✓ Пользователь добавлен в группу vboxusers\033[0m"

# ============================================================
# Отключение KVM через чёрный список
# ============================================================
echo -e "\033[1;33m→ Отключение поддержки KVM...\033[0m"
if lsmod | grep -q kvm_intel; then
    KVM_MODULE="kvm_intel"
elif lsmod | grep -q kvm_amd; then
    KVM_MODULE="kvm_amd"
else
    KVM_MODULE=""
fi

if [ -n "$KVM_MODULE" ]; then
    echo "blacklist $KVM_MODULE" | akhdo tee /etc/modprobe.d/blacklist-kvm-for-virtualbox.conf > /dev/null
    echo -e "\033[1;32m✓ Модуль $KVM_MODULE добавлен в чёрный список\033[0m"
    akhdo rmmod "$KVM_MODULE" 2>/dev/null
    echo -e "\033[1;32m✓ Модуль $KVM_MODULE выгружен\033[0m"
else
    echo -e "\033[1;33m→ KVM не обнаружен\033[0m"
fi

# ============================================================
# ШАГ 6: Установка Extension Pack через epm
# ============================================================
kdialog --title "Лицензионное соглашение Oracle Extension Pack" \
        --warningcontinuecancel "Oracle VM VirtualBox Extension Pack распространяется под проприетарной лицензией PUEL.\n\nБесплатно для личного и образовательного некоммерческого использования.\n\nПодробнее: https://www.virtualbox.org/wiki/ExtensionPack\n\nПродолжить установку?"

if [ $? -eq 0 ]; then
    echo -e "\033[1;33m→ Установка Extension Pack через epm...\033[0m"
    if ! akhdo epm play -y virtualbox-extpack; then
        echo -e "\033[1;31m❌ Ошибка при установке Extension Pack\033[0m"
        kdialog --title "Ошибка" --error "Не удалось установить Extension Pack."
        rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
        exit 1
    fi
    echo -e "\033[1;32m✓ Extension Pack установлен\033[0m"
else
    echo -e "\033[1;33m⚠ Установка Extension Pack отменена пользователем\033[0m"
fi

# ============================================================
# Скачивание Guest Additions ISO
# ============================================================
DOWNLOAD_DIR=$(xdg-user-dir DOWNLOAD 2>/dev/null)
if [ -z "$DOWNLOAD_DIR" ] || [ ! -d "$DOWNLOAD_DIR" ]; then
    DOWNLOAD_DIR="$HOME/Загрузки"
fi

VB_VERSION=$(vboxmanage --version 2>/dev/null | cut -d'r' -f1)
if [ -z "$VB_VERSION" ]; then
    VB_VERSION=$(rpm -q virtualbox --queryformat "%{VERSION}" 2>/dev/null | cut -d'-' -f1)
fi

if [ -n "$VB_VERSION" ]; then
    GUEST_ADDITIONS_URL="https://download.virtualbox.org/virtualbox/$VB_VERSION/VBoxGuestAdditions_$VB_VERSION.iso"
    GUEST_ADDITIONS_FILE="$DOWNLOAD_DIR/VBoxGuestAdditions_$VB_VERSION.iso"

    echo -e "\033[1;33m→ Скачивание гостевых дополнений...\033[0m"
    if [ -f "$GUEST_ADDITIONS_FILE" ]; then
        echo -e "\033[1;32m✓ Гостевые дополнения уже скачаны: $GUEST_ADDITIONS_FILE\033[0m"
    else
        if wget -q --show-progress -O "$GUEST_ADDITIONS_FILE" "$GUEST_ADDITIONS_URL"; then
            echo -e "\033[1;32m✓ Гостевые дополнения скачаны: $GUEST_ADDITIONS_FILE\033[0m"
        else
            echo -e "\033[1;33m⚠ Не удалось скачать гостевые дополнения\033[0m"
        fi
    fi
    echo -e "\033[1;33m→ Гостевые дополнения (.iso) сохранены в папку $DOWNLOAD_DIR\033[0m"
fi

# ============================================================
# Загрузка модуля ядра и запуск сервиса
# ============================================================
echo -e "\033[1;33m→ Загрузка модуля vboxdrv и запуск сервиса...\033[0m"
akhdo modprobe vboxdrv 2>/dev/null
akhdo systemctl restart virtualbox.service 2>/dev/null
akhdo systemctl enable virtualbox.service 2>/dev/null

# ============================================================
# ШАГ 7: Успешное завершение
# ============================================================
rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

echo -e "\033[1;32m========================================\033[0m"
echo -e "\033[1;32m✅ Установка VirtualBox завершена успешно!\033[0m"
echo -e "\033[1;32m========================================\033[0m"
echo -e "\033[1;33m→ Для применения изменений необходимо перезагрузить систему\033[0m"
echo -e "\033[1;33m→ Гостевые дополнения (.iso) находятся в папке $DOWNLOAD_DIR\033[0m"

kdialog --title "Установка VirtualBox" \
        --msgbox "Установка VirtualBox завершена успешно!\n\nДля применения изменений необходимо перезагрузить систему.\n\nГостевые дополнения (.iso) находятся в папке:\n$DOWNLOAD_DIR"
