#!/bin/bash
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mОткат: исправление индикатора копирования\033[0m"
echo -e "\033[1;36m========================================\033[0m"

DIRTY_FILE="/etc/sysctl.d/90-dirty.conf"

if [ -f "$DIRTY_FILE" ]; then
    echo -e "\033[1;33m→ Удаление файла $DIRTY_FILE...\033[0m"
    akhdo rm -f "$DIRTY_FILE"
else
    echo -e "\033[1;33m→ Файл $DIRTY_FILE отсутствует, удаление не требуется.\033[0m"
fi

# sysctl -p здесь не подходит: он лишь заново перечитывает конфиг-файлы, а
# значения параметров уже загружены в ядро и живут там до перезагрузки.
# Поэтому явно возвращаем параметры кэша записи к значениям по умолчанию.
# Порядок важен: любое ненулевое значение в байтовой паре автоматически
# обнуляет процентную, поэтому проценты выставляем последними.
echo -e "\033[1;33m→ Сброс значений кэша записи к значениям по умолчанию...\033[0m"
akhdo sysctl -w vm.dirty_bytes=0 vm.dirty_background_bytes=0
akhdo sysctl -w vm.dirty_ratio=20 vm.dirty_background_ratio=10

echo -e "\033[1;33m→ Текущие значения кэша записи:\033[0m"
echo "    vm.dirty_bytes            = $(cat /proc/sys/vm/dirty_bytes)"
echo "    vm.dirty_background_bytes = $(cat /proc/sys/vm/dirty_background_bytes)"
echo "    vm.dirty_ratio            = $(cat /proc/sys/vm/dirty_ratio)"
echo "    vm.dirty_background_ratio = $(cat /proc/sys/vm/dirty_background_ratio)"

if [ "$(cat /proc/sys/vm/dirty_bytes)" = "0" ] && \
   [ "$(cat /proc/sys/vm/dirty_background_bytes)" = "0" ]; then
    echo -e "\033[1;32m✅ Значения кэша записи возвращены к значениям по умолчанию\033[0m"
else
    echo -e "\033[1;31m⚠ Не удалось сбросить значения кэша записи (ожидались нули).\033[0m"
    echo -e "\033[1;33m  Полный сброс произойдёт при следующей перезагрузке.\033[0m"
fi

STATE_DIR="$HOME/.config/alt-kde-helper/state.d"
rm -f "$STATE_DIR/12_fix_copy_indicator_action.sh"

rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"

echo -e "\033[1;32m✅ Откат выполнен успешно\033[0m"
