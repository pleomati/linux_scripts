import psutil
import time
import os

def clear_terminal():
    # Oczyść terminal w zależności od systemu
    os.system('cls' if os.name == 'nt' else 'clear')

def monitor_cpu_threads():
    while True:
        # Oczyść terminal przed wyświetleniem nowych danych
        clear_terminal()

        # Pobierz wszystkie wątki
        threads = psutil.process_iter(attrs=['pid', 'name', 'cpu_percent', 'cpu_affinity', 'num_threads'])
        
        # Utwórz listę do przechowywania informacji o wątkach
        thread_info = []
        
        for process in threads:
            try:
                # Pobierz informacje o wątku
                cpu_percent = process.info['cpu_percent']
                thread_info.append((process.info['pid'], process.info['name'], cpu_percent))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        
        # Sortuj wątki według CPU percentage
        thread_info.sort(key=lambda x: x[2], reverse=True)
        
        # Uzyskaj częstotliwość CPU
        cpu_freq = psutil.cpu_freq()
        if cpu_freq:
            current_freq = int(cpu_freq.current)  # Częstotliwość w MHz jako liczba całkowita
            # Użycie sekwencji ANSI do ustawienia koloru zielonego
            print(f"\033[92mCPU frequency: {current_freq} MHz\033[0m")  # 92 oznacza zielony kolor
        
        # Wyświetl 4 najwyżej taktowane wątki
        print("Highest:")
        for i in range(min(4, len(thread_info))):
            pid, name, cpu = thread_info[i]
            print(f"PID: {pid}, Name: {name}, Usage: {cpu}%")
        
        # Czekaj 1 sekundę przed kolejnym pomiarem
        time.sleep(1)

if __name__ == "__main__":
    monitor_cpu_threads()
