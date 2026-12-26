#!/bin/bash
sleep 1

echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mОбновление AppImage через Gear Lever\033[0m"
echo -e "\033[1;36m========================================\033[0m"

GEARLEVER_CMD=""
if command -v gearlever >/dev/null 2>&1; then
    GEARLEVER_CMD="gearlever"
elif flatpak list 2>/dev/null | grep -q "it.mijorus.gearlever"; then
    GEARLEVER_CMD="flatpak run it.mijorus.gearlever"
fi

ERROR_OCCURRED=false
GEARLEVER_FAILED=false
APPMAN_FAILED=false
APPMAN_INTERRUPTED=false

if [ -n "$GEARLEVER_CMD" ]; then
    echo -e "\033[1;33m→ Получение списка обновлений...\033[0m"
    UPDATE_LIST=$($GEARLEVER_CMD --list-updates)

    if [ -z "$UPDATE_LIST" ]; then
        echo -e "\033[1;32m✓ Gear Lever: обновлений нет\033[0m"
    else
        UPDATE_PATHS=$(echo "$UPDATE_LIST" | sed -E 's/.*\][[:space:]]+//; s/[[:space:]]+$//')

        get_running_with_updates() {
            local ps_out result path
            ps_out=$(ps -eo args= 2>/dev/null)
            result=""
            while IFS= read -r path; do
                [ -z "$path" ] && continue
                if echo "$ps_out" | grep -qF -- "$path"; then
                    result="${result}  • $(basename "$path")"$'\n'
                fi
            done <<< "$UPDATE_PATHS"
            printf '%s' "${result%$'\n'}"
        }

        GEARLEVER_SKIP=false
        while true; do
            RUNNING=$(get_running_with_updates)
            [ -z "$RUNNING" ] && break

            echo -e "\033[1;33m⚠ Запущены программы с обновлениями\033[0m"
            kdialog --yesno "Перед обновлением AppImage закройте следующие запущенные программы, для которых есть обновления:
${RUNNING}

Пока они открыты, их файлы заблокированы системой, и обновление для них не установится.
Сохраните работу и закройте их вручную.

Готово?
Если нет — обновление AppImage будет пропущено." 2>/dev/null
            if [ $? -ne 0 ]; then
                echo -e "\033[1;33m⚠ Обновление AppImage отложено пользователем, пропуск\033[0m"
                GEARLEVER_SKIP=true
                break
            fi
        done

        if [ "$GEARLEVER_SKIP" = false ]; then
            echo -e "\033[1;33m→ Обновление AppImage через Gear Lever...\033[0m"
            $GEARLEVER_CMD --update --all -y
            if [ $? -ne 0 ]; then
                echo -e "\033[1;31m❌ Ошибка: не удалось обновить AppImage через Gear Lever\033[0m"
                ERROR_OCCURRED=true
                GEARLEVER_FAILED=true
            else
                echo -e "\033[1;32m✓ Gear Lever: обновление выполнено\033[0m"
            fi
        fi
    fi
else
    echo -e "\033[1;33m⚠ Gear Lever не установлен, пропуск\033[0m"
fi

# ---------- AppMan ----------
echo -e "\033[1;36m========================================\033[0m"
echo -e "\033[1;36mОбновление AppImage через appman\033[0m"
echo -e "\033[1;36m========================================\033[0m"

if command -v appman >/dev/null 2>&1; then
    echo -e "\033[1;33m→ Обновление через appman...(таймаут 10 мин.)\033[0m"
    # appman запускает AM-updater каждого приложения в фоне, а те делают
    # сетевые запросы (curl/wget) без таймаутов: при плохой связи или обрыве
    # соединения запрос может зависнуть надолго. Сами ничего не убиваем —
    # каждые ASK_EVERY секунд спрашиваем пользователя, продолжать ли ждать.
    # Время на все приложения у всех разное, поэтому решает пользователь.
    ASK_EVERY=600        # секунд между вопросами (10 минут)
    ASK_EVERY_MIN=$((ASK_EVERY / 60))

    setsid appman update < /dev/null &
    APPMAN_PID=$!

    # При прерывании скрипта (Ctrl+C, закрытие окна konsole) убиваем appman
    # вместе с потомками: он в отдельной сессии (setsid), поэтому сам не
    # попадёт под общий сигнал и иначе остался бы висеть.
    trap 'kill -TERM -"$APPMAN_PID" 2>/dev/null; exit 130' INT TERM HUP

    APPMAN_RC=0
    WAITED=0
    while :; do
        sleep "$ASK_EVERY" & TIMER_PID=$!
        wait -n "$APPMAN_PID" "$TIMER_PID" 2>/dev/null

        if ! kill -0 "$APPMAN_PID" 2>/dev/null; then
            # appman завершился раньше вопроса
            kill "$TIMER_PID" 2>/dev/null
            wait "$TIMER_PID" 2>/dev/null
            wait "$APPMAN_PID" 2>/dev/null
            APPMAN_RC=$?
            break
        fi

        kill "$TIMER_PID" 2>/dev/null
        wait "$TIMER_PID" 2>/dev/null
        WAITED=$((WAITED + ASK_EVERY))

        echo -e "\033[1;33m⏳ appman работает уже $((WAITED / 60)) мин — возможно, проблемы со связью.\033[0m"
        if ! kdialog --title "Обновление AppImage" \
                --yesno "Обновление через appman идёт уже $((WAITED / 60)) мин.\n\nЭто может означать проблемы со связью: приложения с медленным соединением могут скачиваться долго.\n\nПродолжать ждать?\nДа — ждать дальше.\nНет — прервать обновление через appman (остальные действия продолжатся)." 2>/dev/null; then
            echo -e "\033[1;33m⚠ Обновление через appman прервано пользователем\033[0m"
            echo -e "\033[1;33m  Переподключите сеть и повторите действие, когда связь появится.\033[0m"
            kill -TERM -"$APPMAN_PID" 2>/dev/null
            sleep 3
            kill -KILL -"$APPMAN_PID" 2>/dev/null
            wait "$APPMAN_PID" 2>/dev/null
            APPMAN_INTERRUPTED=true
            break
        fi
    done

    trap - INT TERM HUP

    if [ "$APPMAN_INTERRUPTED" = true ]; then
        # Пользователь сам прервал — это не ошибка, остальные действия продолжаются.
        :
    elif [ "$APPMAN_RC" -ne 0 ]; then
        echo -e "\033[1;31m❌ Ошибка: не удалось обновить AppImage через appman\033[0m"
        ERROR_OCCURRED=true
        APPMAN_FAILED=true
    else
        echo -e "\033[1;32m✓ appman: обновление выполнено\033[0m"
    fi
else
    echo -e "\033[1;33m⚠ appman не установлен, пропуск\033[0m"
fi

# ---------- Итог ----------
if [ "$APPMAN_INTERRUPTED" = true ]; then
    # Пользователь сам прервал обновление через appman: скрипт НЕ удаляем
    # из очереди, чтобы можно было переподключить сеть и повторить.
    echo -e "\033[1;33m⚠ Обновление AppImage не завершено (appman прерван пользователем).\033[0m"
    echo -e "\033[1;33m  Очередь не очищена — можно переподключить сеть и повторить действие.\033[0m"
    exit 1
elif [ "$ERROR_OCCURRED" = true ]; then
    FAILED_STAGES=""
    [ "$GEARLEVER_FAILED" = true ] && FAILED_STAGES="Gear Lever"
    if [ "$APPMAN_FAILED" = true ]; then
        [ -n "$FAILED_STAGES" ] && FAILED_STAGES="${FAILED_STAGES} и "
        FAILED_STAGES="${FAILED_STAGES}appman"
    fi
    echo -e "\033[1;31m❌ Не удалось обновить AppImage через ${FAILED_STAGES}. Очередь не очищена.\033[0m"
    exit 1
else
    rm -f "/tmp/alt-kde-helper-actions-$USER/$(basename "$0")"
    echo -e "\033[1;32m✅ Обновление AppImage завершено\033[0m"
    exit 0
fi
