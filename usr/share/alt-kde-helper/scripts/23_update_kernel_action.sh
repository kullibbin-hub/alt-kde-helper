#!/bin/bash
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mОбновление / удаление ядер\033[0m"
echo -e "\033[1;36m========================================\033[0m"

# Запрос подтверждения через kdialog
kdialog --title "Обновление ядра" \
        --yesno "Внимание! Сейчас будет выполнено обновление ядра.\n\nВнимательно следите за выводом в терминале.\n\nПосле установки выбранного ядра, можно будет удалить старые неиспользуемые ядра, согласившись явно на вопрос об удалении.\n\nТекущее и свежеустановленные ядра удалены не будут.\n\nВ случае проблем при загрузке с новым ядром — всегда можно выбрать предыдущее ядро в меню загрузчика (Grub) при включении компьютера (второй пункт).\n\nПродолжить?"
if [ $? -ne 0 ]; then
    echo -e "\033[1;33m⚠ Обновление ядра отменено пользователем\033[0m"
    rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
    exit 0
fi

echo -e "\033[1;33m→ Обновление списков пакетов (apt)...\033[0m"
if ! "$AKH_SCRIPTS_DIR/apt-get_update.sh"; then
    echo -e "\033[1;31m❌ Ошибка: не удалось обновить списки пакетов\033[0m"
    exit 1
fi

# Текущее ядро
CURRENT_KERNEL=$(uname -r)
CURRENT_VERSION=$(echo "$CURRENT_KERNEL" | cut -d'-' -f1)
echo -e "\033[1;36mТекущее ядро: $CURRENT_KERNEL\033[0m"

############################################################################
# Проверка драйверов для нового ядра.
#
# Зачем это нужно. Часть драйверов в текущем ядре ставится отдельными
# пакетами (например, драйвер Wi-Fi rtl8812au). В новом ядре такие драйверы
# часто уже встроены, и отдельного пакета для них нет. Программа обновления
# ядра видит «пакета нет» и отказывается ставить ядро, хотя драйвер на самом
# деле есть. Здесь мы скачиваем новое ядро и проверяем, поддерживает ли оно
# всё оборудование. Пользователю знать про «модули» ничего не нужно.
############################################################################

KH_WORK=""
KH_CACHE=""
TGT_RPM=""

# Преобразует строки modules.alias в список ID устройств.
# USB -> uКОД_ПРОИЗВОДИТЕЛЯ:КОД_УСТРОЙСТВА, PCI -> pКОД:КОД
kh_ids_from_alias() {
    awk '
      /^alias / {
        a = $2
        if (a ~ /^usb:v[0-9A-Fa-f]{4}p[0-9A-Fa-f]{4}/) {
          print "u" toupper(substr(a, 6, 4)) ":" toupper(substr(a, 11, 4)); next
        }
        if (a ~ /^pci:v[0-9A-Fa-f]{8}d/) {
          v = toupper(substr(a, 6, 8)); d = substr(a, 15)
          sub(/[^0-9A-Fa-f*].*$/, "", d)
          print "p" v ":" toupper(d)
        }
      }'
}

# Проверяет, есть ли поддержка драйвера в новом ядре.
#   $1=имя модуля (напр. rtl8812au)   $2=flavour целевого ядра (напр. 6.18)
#   $3=файл со списком ID целевого ядра   $4=flavour текущего ядра   $5=рабочий каталог
# Возвраты:
#   0 — драйвер есть в новом ядре (пакет для нового ядра либо все устройства покрыты);
#   1 — покрыта только часть устройств (нужно спросить пользователя);
#   2 — драйвера в новом ядре нет (ставит нельзя).
kh_driver_in_target() {
    local name="$1" tgt_flavour="$2" tgt_ids="$3" cur_flavour="$4" work="$5"
    local pkg="kernel-modules-$name-$cur_flavour" cur_alias bn tot cov n

    # 1. Драйвер есть отдельным пакетом для нового ядра — вопросов нет.
    if apt-cache pkgnames 2>/dev/null | grep -q "^kernel-modules-$name-$tgt_flavour#"; then
        return 0
    fi

    # 2. Был ли он в текущем ядре? Берём список его файлов-драйверов.
    rpm -q "$pkg" >/dev/null 2>&1 || return 2
    rpm -ql "$pkg" 2>/dev/null \
        | grep -oE '[^/]+\.ko(\.zst)?$' \
        | sed 's/\.ko\.zst$//; s/\.ko$//' | sort -u > "$work/bn"
    [ -s "$work/bn" ] || return 2

    # 3. Собираем ID устройств этих драйверов из описания текущего ядра
    #    (читается без прав администратора: /lib/modules/*/modules.alias).
    cur_alias="/lib/modules/$(uname -r)/modules.alias"
    : > "$work/ids"
    while read -r bn; do
        n=$(echo "$bn" | tr '-' '_')
        grep -E "[[:space:]]${n}\$" "$cur_alias" 2>/dev/null \
            | kh_ids_from_alias >> "$work/ids"
    done < "$work/bn"
    sort -u "$work/ids" -o "$work/ids"

    tot=$(wc -l < "$work/ids")
    # Нет аппаратных ID и нет пакета для нового ядра (напр. virtualbox) — ставить нельзя.
    [ "$tot" -gt 0 ] || return 2

    # 4. Сколько этих устройств поддерживает новое ядро.
    cov=$(comm -12 "$work/ids" "$tgt_ids" | wc -l)
    [ "$cov" -eq "$tot" ] && return 0
    [ "$cov" -gt 0 ] && return 1
    return 2
}

# Скачивание файла с показом объёма: $1=URL $2=куда сохранить
kh_download() {
    local url="$1" dest="$2" pid mon sz
    curl -fsSL -o "$dest.part" "$url" & pid=$!
    (
        while kill -0 "$pid" 2>/dev/null; do
            sz=$(stat -c%s "$dest.part" 2>/dev/null || echo 0)
            printf "\r\033[K   Скачано: ~%d МБ" "$((sz / 1048576))"
            sleep 1
        done
    ) & mon=$!
    wait "$pid"; local rc=$?
    kill "$mon" 2>/dev/null; wait "$mon" 2>/dev/null; printf "\r\033[K"
    if [ $rc -eq 0 ]; then mv -f "$dest.part" "$dest"; fi
    return $rc
}

# Удаляет папку со скачанными для проверки ядрами.
# Вызывается при ЛЮБОМ выходе из процедуры обновления (установили ядро,
# отказались, ошибка, закрыли окно) — копить эти файлы не нужно.
kh_cleanup() {
    [ -n "$KH_CACHE" ] && rm -rf "$KH_CACHE"
    [ -n "$KH_WORK" ] && rm -rf "$KH_WORK"
}
trap kh_cleanup EXIT

# На случай, если папка осталась от предыдущего жёсткого прерывания
# (trap не срабатывает при SIGKILL) — чистим её сразу при старте.
rm -rf "${XDG_CACHE_HOME:-$HOME/.cache}/alt-kde-helper/kernel-check"

# По умолчанию «новое ядро» = текущее. Если пользователь установит новое — переопределим.
SELECTED_VERSION="$CURRENT_VERSION"
SELECTED_SHORT=""
SELECTED_KERNEL=""

# Все длинные имена ядер, известные APT
echo -e "\033[1;33m→ Поиск доступных ядер...\033[0m"
LONG_NAMES=()
SHORT_NAMES=()
STATUS=()
while read -r long; do
    left="${long%%#*}"
    rest="${long#*#}"
    ver="${rest%%:*}"
    short="${left}-${ver}"
    short_version=$(echo "$short" | sed 's/^kernel-image-[0-9.]*-\([0-9.]*\)-.*/\1/')
    if [ "$short_version" != "$CURRENT_VERSION" ]; then
        # Определяем статус: установлено или доступно
        if rpm -qa | grep -q "^${short}\.x86_64$"; then
            STATUS+=("установлено")
        else
            STATUS+=("доступно для загрузки")
        fi
        LONG_NAMES+=("$long")
        SHORT_NAMES+=("$short")
    fi
done < <(apt-cache pkgnames | grep '^kernel-image-[0-9]' | grep '#' | sort -V)

if [ ${#LONG_NAMES[@]} -eq 0 ]; then
    echo -e "\033[1;33m⚠ Новых версий ядра нет\033[0m"
else
    # Показываем список
    echo -e "\033[1;36mДоступные ядра для установки:\033[0m"
    echo ""
    for i in "${!SHORT_NAMES[@]}"; do
        printf "%3d) %s - %s\n" "$((i+1))" "${SHORT_NAMES[$i]}" "${STATUS[$i]}"
    done
    TOTAL_COUNT=${#LONG_NAMES[@]}
    printf "%3d) %s\n" 0 "Не устанавливать новое ядро"
    echo ""

    # Выбор
    while true; do
        read -r -p "Выберите номер ядра для установки (0-$TOTAL_COUNT): " CHOICE

        if [ -z "$CHOICE" ]; then
            echo -e "\033[1;31m❌ Ввод некорректный. Попробуйте снова.\033[0m"
            continue
        fi

        if ! [[ "$CHOICE" =~ ^[0-9]+$ ]]; then
            echo -e "\033[1;31m❌ Ввод некорректный. Введите число.\033[0m"
            continue
        fi

        if [ "$CHOICE" -gt "$TOTAL_COUNT" ]; then
            echo -e "\033[1;31m❌ Ввод некорректный. Номер должен быть от 0 до $TOTAL_COUNT.\033[0m"
            continue
        fi

        break
    done

    if [ "$CHOICE" != "0" ]; then
        IDX=$((CHOICE-1))
        SELECTED_KERNEL="${LONG_NAMES[$IDX]}"
        SELECTED_SHORT="${SHORT_NAMES[$IDX]}"

        # Dry-run
        echo -e "\033[1;33m→ Проверка ядра: $SELECTED_SHORT\033[0m"
        echo ""

        DRY_RUN_OUTPUT=$(echo "n" | akhdo update-kernel -n --fw -r "$SELECTED_KERNEL" 2>&1)
        echo "$DRY_RUN_OUTPUT"
        echo ""

        # --- Проверка: подходит ли новое ядро для этого компьютера ---
        # update-kernel может сообщить, что каких-то драйверов нет отдельными
        # пакетами. Это бывает и тогда, когда драйвер уже встроен в новое ядро.
        # Чтобы не отказать по ошибке, скачиваем новое ядро и проверяем его.
        if echo "$DRY_RUN_OUTPUT" | grep -q "ATTENTION: Selected kernel does not have"; then

            # Список таких драйверов — на строке сразу после "installed for your
            # currently booted ... kernel:".
            MISSING_MODS=$(echo "$DRY_RUN_OUTPUT" | awk '
                /^ATTENTION: Selected kernel does not have/ { att=1; next }
                att && /kernel:$/ { names=1; next }
                names { gsub(/^[ \t]+/, ""); print; exit }')

            echo ""
            echo -e "\033[1;33m→ Проверяем, поддерживает ли новое ядро всё оборудование...\033[0m"

            TGT_FLAVOUR="${SELECTED_KERNEL%%#*}"; TGT_FLAVOUR="${TGT_FLAVOUR#kernel-image-}"
            CUR_FLAVOUR="$CURRENT_VERSION"
            rpm -q "kernel-image-$CUR_FLAVOUR" >/dev/null 2>&1 \
                || CUR_FLAVOUR=$(uname -r | sed 's/^[0-9.]*-//; s/-.*$//')

            # Адрес пакета нового ядра в интернете.
            TGT_PKG="kernel-image-$TGT_FLAVOUR"
            KH_APTCACHE="${TMPDIR:-/tmp}/alt-kde-helper-aptcache"
            mkdir -p "$KH_APTCACHE/partial"
            TGT_URL=$(apt-get -o Dir::Cache::archives="$KH_APTCACHE" --print-uris install \
                        -y --reinstall "$TGT_PKG" 2>/dev/null \
                      | grep -oE "https?://[^']+kernel-image[^']*\.rpm" | head -1)
            [ -n "$TGT_URL" ] || TGT_URL=$(apt-get -o Dir::Cache::archives="$KH_APTCACHE" \
                        --print-uris install -y "$SELECTED_KERNEL" 2>/dev/null \
                      | grep -oE "https?://[^']+kernel-image[^']*\.rpm" | head -1)

            KH_CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/alt-kde-helper/kernel-check"
            mkdir -p "$KH_CACHE"
            TGT_RPM="$KH_CACHE/${TGT_URL##*/}"

            if [ -n "$TGT_URL" ] && [ ! -f "$TGT_RPM" ]; then
                echo -e "\033[1;33m→ Скачиваем новое ядро для проверки (это займёт немного времени)...\033[0m"
                if ! kh_download "$TGT_URL" "$TGT_RPM"; then
                    echo -e "\033[1;31m❌ Не удалось скачать ядро для проверки модулей.\033[0m"
                    echo -e "\033[1;33m   Проверьте подключение к интернету и попробуйте позже.\033[0m"
                    rm -f "$TGT_RPM.part"
                    rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
                    exit 0
                fi
            fi

            if [ -z "$TGT_URL" ] || [ ! -f "$TGT_RPM" ]; then
                echo -e "\033[1;31m❌ Не удалось скачать ядро для проверки модулей.\033[0m"
                echo -e "\033[1;33m   Проверьте подключение к интернету и попробуйте позже.\033[0m"
                rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
                exit 0
            fi

            # Достаём из ядра описание «какие устройства оно поддерживает».
            KH_WORK=$(mktemp -d "${TMPDIR:-/tmp}/akh-kernel-check-XXXXXX")
            ( cd "$KH_WORK" && rpm2cpio "$TGT_RPM" 2>/dev/null \
                | cpio -idm --quiet --no-absolute-filenames "*modules.alias" 2>/dev/null )
            TGT_ALIAS=$(find "$KH_WORK" -path '*modules.alias' -type f | head -1)
            if [ -z "$TGT_ALIAS" ]; then
                echo -e "\033[1;31m❌ Не удалось проверить модули: описание ядра не найдено.\033[0m"
                echo -e "\033[1;33m   Установка отменена. Попробуйте позже.\033[0m"
                rm -rf "$KH_WORK"
                rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
                exit 0
            fi
            kh_ids_from_alias < "$TGT_ALIAS" | sort -u > "$KH_WORK/target.ids"

            KH_OK=""; KH_MISS=""; KH_PARTIAL=""
            for m in $MISSING_MODS; do
                kh_driver_in_target "$m" "$TGT_FLAVOUR" "$KH_WORK/target.ids" "$CUR_FLAVOUR" "$KH_WORK"
                case $? in
                    0) KH_OK="$KH_OK $m" ;;
                    1) KH_PARTIAL="$KH_PARTIAL $m" ;;
                    *) KH_MISS="$KH_MISS $m" ;;
                esac
            done
            rm -rf "$KH_WORK"; KH_WORK=""

            # В новом ядре нет части драйверов — ставить нельзя.
            if [ -n "$KH_MISS" ]; then
                echo ""
                echo -e "\033[1;31m❌ Новое ядро не подходит для этого компьютера.\033[0m"
                echo -e "\033[1;33m   В нём нет драйверов для части оборудования, которые есть\033[0m"
                echo -e "\033[1;33m   в текущем ядре. Чтобы не нарушить работу системы,\033[0m"
                echo -e "\033[1;33m   обновление ядра отменено.\033[0m"
                echo -e "\033[1;33m   Попробуйте позже — возможно, драйверы появятся в обновлении.\033[0m"
                rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
                exit 0
            fi

            # Часть устройств поддерживается новым ядром, часть — нет.
            # Спрашиваем пользователя, ведь конкретно его устройство может работать.
            if [ -n "$KH_PARTIAL" ]; then
                echo ""
                echo -e "\033[1;33m⚠ Внимание! Часть оборудования может не заработать на новом ядре.\033[0m"
                echo -e "\033[1;33m   Для части устройств новое ядро подходит, для остальных — нет.\033[0m"
                echo -e "\033[1;33m   Речь идёт о редких видах оборудования.$KH_PARTIAL\033[0m"
                echo -e "\033[1;33m   Если что-то перестанет работать, при загрузке можно выбрать\033[0m"
                echo -e "\033[1;33m   старое ядро в меню загрузчика (второй пункт).\033[0m"
                read -r -p "Продолжить установку ядра? [y/N]: " KH_PARTIAL_ANS
                if ! [[ "$KH_PARTIAL_ANS" =~ ^[YyДд]$ ]]; then
                    echo -e "\033[1;33m⚠ Установка отменена пользователем.\033[0m"
                    rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
                    exit 0
                fi
            fi

            echo -e "\033[1;32m✔ Проверка пройдена: новое ядро поддерживает оборудование этого компьютера.\033[0m"
        fi

        echo -e "\033[1;32m✅ Установка возможна.\033[0m"

        while true; do
            read -r -p "Установить ядро $SELECTED_SHORT? [Y/n]: " INSTALL_CHOICE
            if [ -z "$INSTALL_CHOICE" ] || [[ "$INSTALL_CHOICE" =~ ^[YyДд]$ ]]; then
                break
            elif [[ "$INSTALL_CHOICE" =~ ^[NnНн]$ ]]; then
                # Отказ от установки. Идём в блок удаления старых.
                SELECTED_KERNEL=""
                SELECTED_SHORT=""
                break
            else
                echo -e "\033[1;31m❌ Ввод некорректный. Введите Y или N.\033[0m"
            fi
        done

        if [ -n "$SELECTED_KERNEL" ]; then
            echo -e "\033[1;32m→ Устанавливается ядро: $SELECTED_SHORT\033[0m"
            echo ""

            # Бонус: ядро уже скачано для проверки — кладём его в кэш пакетов,
            # чтобы установка не скачивала те же 130 МБ повторно.
            # Саму папку проверки удалит kh_cleanup при выходе.
            if [ -n "$TGT_RPM" ] && [ -f "$TGT_RPM" ]; then
                akhdo cp -f "$TGT_RPM" /var/cache/apt/archives/ 2>/dev/null || true
            fi

            yes | akhdo update-kernel --fw -r "$SELECTED_KERNEL"
            EXIT_CODE=${PIPESTATUS[1]}

            if [ $EXIT_CODE -ne 0 ]; then
                echo -e "\033[1;31m❌ Ошибка при установке ядра\033[0m"
                kdialog --title "Обновление ядра" \
                        --error "Произошла ошибка при установке ядра.\n\nПодробности смотрите в терминале."
                exit 1
            fi

            # Переключаем загрузку по умолчанию на выбранное ядро
            left="${SELECTED_KERNEL%%#*}"
            rest="${SELECTED_KERNEL#*#}"
            ver="${rest%%:*}"
            flavour="${left#kernel-image-}"
            version="${ver%-alt*}"
            release="${ver##*-}"
            installkernel_arg="${version}-${flavour}-${release}"

            echo -e "\033[1;32m→ Переключение загрузки по умолчанию на $installkernel_arg\033[0m"
            echo ""

            akhdo installkernel "$installkernel_arg"
            if [ $? -ne 0 ]; then
                echo -e "\033[1;31m❌ Ошибка при переключении загрузки по умолчанию\033[0m"
                kdialog --title "Обновление ядра" \
                        --error "Ядро установлено, но не удалось переключить загрузку по умолчанию.\n\nПодробности смотрите в терминале."
                exit 1
            fi

            echo -e "\033[1;32m✅ Ядро установлено, загрузка по умолчанию переключена\033[0m"

            # Версия нового ядра для блока удаления
            SELECTED_VERSION="$version"
        fi
    fi
fi

# Установленные короткие имена
INSTALLED_SHORT=$(rpm -qa | grep '^kernel-image-[0-9]' | sed 's/\.x86_64$//')

# Формируем список на удаление
KERNELS_TO_REMOVE=()
while read -r pkg; do
    pkg_version=$(echo "$pkg" | sed 's/^kernel-image-[0-9.]*-\([0-9.]*\)-.*/\1/')
    if [ "$pkg_version" != "$CURRENT_VERSION" ] && [ "$pkg_version" != "$SELECTED_VERSION" ]; then
        KERNELS_TO_REMOVE+=("$pkg")
    fi
done < <(echo "$INSTALLED_SHORT")

if [ ${#KERNELS_TO_REMOVE[@]} -gt 0 ]; then
    echo -e "\033[1;36m\nВ системе обнаружены старые ядра:\033[0m"
    echo -e "\033[1;32mТекущее ядро: $CURRENT_KERNEL\033[0m"
    if [ -n "$SELECTED_SHORT" ]; then
        echo -e "\033[1;32mНовое ядро: $SELECTED_SHORT\033[0m"
    fi
    echo -e "\033[1;33mЯдра на удаление:\033[0m"
    for pkg in "${KERNELS_TO_REMOVE[@]}"; do
        echo "  $pkg"
    done
    echo ""

    while true; do
        read -r -p "Удалить старые ядра? [y/N]: " REMOVE_CHOICE

        if [[ "$REMOVE_CHOICE" =~ ^[YyДд]$ ]]; then
            echo -e "\033[1;33m→ Удаление старых ядер...\033[0m"
            for pkg in "${KERNELS_TO_REMOVE[@]}"; do
                long=""
                for l in "${LONG_NAMES[@]}"; do
                    left="${l%%#*}"
                    rest="${l#*#}"
                    ver="${rest%%:*}"
                    s="${left}-${ver}"
                    if [ "$s" = "$pkg" ]; then
                        long="$l"
                        break
                    fi
                done
                if [ -n "$long" ]; then
                    echo "Удаляется: $pkg"
                    akhdo apt-get remove -y "$long"
                else
                    echo -e "\033[1;33m⚠ Не найдено длинное имя для $pkg, пропуск\033[0m"
                fi
            done
            echo -e "\033[1;32m✅ Старые ядра удалены\033[0m"
            break
        elif [ -z "$REMOVE_CHOICE" ] || [[ "$REMOVE_CHOICE" =~ ^[NnНн]$ ]]; then
            echo -e "\033[1;33m⚠ Удаление старых ядер отменено\033[0m"
            break
        else
            echo -e "\033[1;31m❌ Ввод некорректный. Введите Y или N.\033[0m"
        fi
    done
else
    echo -e "\033[1;33m⚠ Старых ядер для удаления нет\033[0m"
fi

if [ -n "$SELECTED_SHORT" ]; then
    echo ""
    echo -e "\033[1;33m→ Для применения нового ядра требуется перезагрузка\033[0m"
fi
rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
