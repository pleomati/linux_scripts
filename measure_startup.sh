#!/bin/bash
# Mierzy czas uruchamiania VMware Player i Firefoksa
# Użycie: ./measure_startup.sh [firefox|vmware|both]
export LC_ALL=C
set -u

# --- Konfiguracja ---
FIREFOX_CMD="/snap/bin/firefox"
VMWARE_CMD="vmplayer"          # lub "vmware" jeśli masz tylko to
TIMEOUT=120                    # maksymalny czas oczekiwania w sekundach
REPEATS=3                      # ile razy powtórzyć pomiar

# --- Funkcje pomocnicze ---

# Czeka aż okno aplikacji się pojawi (używa xdotool lub wmctrl)
wait_for_window() {
    local app_name="$1"
    local start_time="$2"
    local deadline=$((start_time + TIMEOUT))

    while [ "$(date +%s)" -lt "$deadline" ]; do
        if command -v xdotool >/dev/null 2>&1; then
            if xdotool search --name "$app_name" >/dev/null 2>&1; then
                return 0
            fi
        elif command -v wmctrl >/dev/null 2>&1; then
            if wmctrl -l | grep -qi "$app_name"; then
                return 0
            fi
        else
            # brak narzędzi - czekaj aż proces będzie działał
            if pgrep -f "$app_name" >/dev/null 2>&1; then
                return 0
            fi
        fi
        sleep 0.2
    done
    return 1
}

# Zamyka aplikację po nazwie procesu (np. "firefox", "vmplayer")
close_app() {
    local proc_name="$1"

    # najpierw spróbuj zamknąć okno
    if command -v wmctrl >/dev/null 2>&1; then
        wmctrl -c "$proc_name" 2>/dev/null
    fi

    # delikatne zabicie
    pkill -f "$proc_name" 2>/dev/null

    # dla Firefoksa snap dodatkowo zabij proces snap run
    if [ "$proc_name" = "firefox" ]; then
        pkill -9 -f "snap run firefox" 2>/dev/null
    fi

    sleep 2
    # wymuś zabicie
    pkill -9 -f "$proc_name" 2>/dev/null
    sleep 1
}

# Główna funkcja pomiaru
measure() {
    local label="$1"
    local cmd="$2"
    local window_name="$3"
    local proc_name="$4"

    echo "=== Pomiar: $label ==="
    for i in $(seq 1 "$REPEATS"); do
        # upewnij się że aplikacja nie działa
        pkill -9 -f "$proc_name" 2>/dev/null
        if [ "$proc_name" = "firefox" ]; then
            pkill -9 -f "snap run firefox" 2>/dev/null
        fi
        sleep 2

        local start
        start=$(date +%s.%N)
        "$cmd" >/dev/null 2>&1 &

        if wait_for_window "$window_name" "$(date +%s)"; then
            local end
            end=$(date +%s.%N)
            local elapsed
            elapsed=$(echo "$end - $start" | bc)
            printf "  Próba %d: %.2f s\n" "$i" "$elapsed"
        else
            echo "  Próba $i: TIMEOUT (${TIMEOUT}s) - okno się nie pojawiło"
        fi

        close_app "$proc_name"
        sleep 2
    done
    echo
}

# --- Sprawdzenie zależności ---
if ! command -v bc >/dev/null 2>&1; then
    echo "Brak 'bc'. Zainstaluj: sudo apt install bc"
    exit 1
fi

if ! command -v xdotool >/dev/null 2>&1 && ! command -v wmctrl >/dev/null 2>&1; then
    echo "Uwaga: brak xdotool/wmctrl - pomiar będzie mniej dokładny."
    echo "Zainstaluj: sudo apt install xdotool wmctrl"
    echo
fi

# --- Główna logika ---
case "${1:-both}" in
    firefox) measure "Firefox" "$FIREFOX_CMD" "Mozilla Firefox" "firefox" ;;
    vmware)  measure "VMware Player" "$VMWARE_CMD" "VMware" "vmplayer" ;;
    both)
        measure "Firefox" "$FIREFOX_CMD" "Mozilla Firefox" "firefox"
        measure "VMware Player" "$VMWARE_CMD" "VMware" "vmplayer"
        ;;
    *)
        echo "Użycie: $0 [firefox|vmware|both]"
        exit 1
        ;;
esac

echo "Gotowe."