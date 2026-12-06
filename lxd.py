import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import subprocess
import os
import re
import webbrowser
from tkxterm import Terminal


class LXDClientGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("LXD GUI Client")
        self.root.geometry("1200x700")

        self._setup_toolbar()

        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill='both', expand=True, padx=5, pady=5)

        self.tab_manage = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_manage, text='Zarządzanie')
        self._setup_manage_tab()

        self.tab_terminal = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_terminal, text='Terminal')
        self._setup_terminal_tab()

        self.tab_files = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_files, text='Pliki')
        self._setup_files_tab()

        self.tab_resources = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_resources, text='Zasoby')
        self._setup_resources_tab()

        self.refresh_containers()
        self.root.after(300, self._refresh_file_combo)

    # ==================== PASEK NARZĘDZI ====================

    def _setup_toolbar(self):
        toolbar = ttk.Frame(self.root, relief='raised', borderwidth=1)
        toolbar.pack(fill='x', side='top')

        ttk.Button(toolbar, text="🔄 Odśwież", command=self.refresh_containers).pack(side='left', padx=2, pady=2)
        ttk.Separator(toolbar, orient='vertical').pack(side='left', fill='y', padx=5, pady=2)
        ttk.Button(toolbar, text="▶ Start", command=lambda: self._action_on_selected('start')).pack(side='left', padx=2, pady=2)
        ttk.Button(toolbar, text="⏹ Stop", command=lambda: self._action_on_selected('stop')).pack(side='left', padx=2, pady=2)
        ttk.Button(toolbar, text="🔄 Restart", command=lambda: self._action_on_selected('restart')).pack(side='left', padx=2, pady=2)
        ttk.Separator(toolbar, orient='vertical').pack(side='left', fill='y', padx=5, pady=2)
        ttk.Button(toolbar, text="🗑 Usuń", command=self._delete_selected).pack(side='left', padx=2, pady=2)

    def _run_cmd(self, cmd, capture=True):
        try:
            result = subprocess.run(cmd, capture_output=capture, text=True, shell=True)
            if result.returncode != 0 and result.stderr:
                return None, result.stderr
            return result.stdout, None
        except Exception as e:
            return None, str(e)

    # ==================== ZAKŁADKA ZARZĄDZANIA ====================

    def _setup_manage_tab(self):
        frame_list = ttk.LabelFrame(self.tab_manage, text="Kontenery")
        frame_list.pack(fill='both', expand=True, padx=10, pady=5)

        self.tree = ttk.Treeview(frame_list, columns=('status_icon', 'status', 'ipv4'), show='tree headings')
        self.tree.heading('#0', text='Nazwa')
        self.tree.heading('status_icon', text='')
        self.tree.heading('status', text='Status')
        self.tree.heading('ipv4', text='IPv4')
        self.tree.column('#0', width=200)
        self.tree.column('status_icon', width=30, anchor='center')
        self.tree.column('status', width=100)
        self.tree.column('ipv4', width=150)

        self.tree.tag_configure('running', foreground='green')
        self.tree.tag_configure('stopped', foreground='gray')
        self.tree.pack(fill='both', expand=True, side='left')

        scrollbar = ttk.Scrollbar(frame_list, orient="vertical", command=self.tree.yview)
        scrollbar.pack(side='right', fill='y')
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.bind('<Double-1>', self._on_container_double_click)
        self.tree.bind('<Button-3>', self._on_tree_right_click)

        self.context_menu = tk.Menu(self.root, tearoff=0)
        self.context_menu.add_command(label="🌐 Otwórz w przeglądarce", command=self._open_ip_in_browser)
        self.context_menu.add_command(label="📋 Kopiuj adres IP", command=self._copy_ip_to_clipboard)

    def refresh_containers(self):
        for i in self.tree.get_children():
            self.tree.delete(i)

        output, err = self._run_cmd("lxc list --format csv -c ns4")
        if err:
            messagebox.showerror("Błąd", f"Nie udało się pobrać listy kontenerów: {err}")
            return

        for line in output.strip().split('\n'):
            if not line:
                continue
            parts = line.split(',')
            if len(parts) >= 2:
                name = parts[0]
                status = parts[1]
                ipv4 = parts[2] if len(parts) > 2 else ''

                if status.upper() == "RUNNING":
                    icon = "🟢"
                    tag = 'running'
                else:
                    icon = "⚪"
                    tag = 'stopped'

                self.tree.insert('', 'end', text=name, values=(icon, status, ipv4), tags=(tag,))

        self._refresh_term_combo()
        self._refresh_file_combo()
        self._refresh_container_files()
        self._refresh_resources_combo()

    def _get_selected_name(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Brak wyboru", "Wybierz kontener z listy.")
            return None
        return self.tree.item(selected[0], 'text')

    def _on_container_double_click(self, event):
        name = self._get_selected_name()
        if name:
            self.notebook.select(self.tab_terminal)
            self.term_container_var.set(name)
            self._connect_terminal()

    def _on_tree_right_click(self, event):
        row_id = self.tree.identify_row(event.y)
        column = self.tree.identify_column(event.x)

        if not row_id:
            return

        self.tree.selection_set(row_id)
        values = self.tree.item(row_id, 'values')
        ipv4_raw = values[2] if len(values) > 2 else ''
        ipv4 = ipv4_raw.split()[0] if ipv4_raw else ''

        self._context_ip = ipv4
        self._context_container = self.tree.item(row_id, 'text')

        if column == '#3' and ipv4:
            self.context_menu.tk_popup(event.x_root, event.y_root)

    def _open_ip_in_browser(self):
        ip = getattr(self, '_context_ip', '')
        if not ip:
            messagebox.showwarning("Brak adresu IP", "Ten kontener nie ma przypisanego adresu IPv4.")
            return
        url = f"http://{ip}"
        try:
            webbrowser.open(url)
        except Exception as e:
            messagebox.showerror("Błąd", f"Nie udało się otworzyć przeglądarki:\n{e}")

    def _copy_ip_to_clipboard(self):
        ip = getattr(self, '_context_ip', '')
        if not ip:
            messagebox.showwarning("Brak adresu IP", "Ten kontener nie ma przypisanego adresu IPv4.")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(ip)
        self.root.update()
        messagebox.showinfo("Skopiowano", f"Adres IP {ip} został skopiowany do schowka.")

    def _action_on_selected(self, action):
        name = self._get_selected_name()
        if not name:
            return
        self._run_cmd(f"lxc {action} {name}", capture=True)
        self.refresh_containers()

    def _delete_selected(self):
        name = self._get_selected_name()
        if not name:
            return
        if messagebox.askyesno("Potwierdź", f"Czy na pewno chcesz usunąć kontener {name}?"):
            self._run_cmd(f"lxc delete -f {name}", capture=True)
            self.refresh_containers()

    # ==================== ZAKŁADKA TERMINALA ====================

    def _setup_terminal_tab(self):
        frame_top = ttk.Frame(self.tab_terminal)
        frame_top.pack(fill='x', padx=10, pady=5)

        ttk.Label(frame_top, text="Kontener:").pack(side='left')
        self.term_container_var = tk.StringVar()
        self.term_combo = ttk.Combobox(frame_top, textvariable=self.term_container_var, state='readonly')
        self.term_combo.pack(side='left', padx=5, fill='x', expand=True)

        ttk.Button(frame_top, text="Połącz", command=self._connect_terminal).pack(side='left', padx=5)

        self.terminal_widget = Terminal(self.tab_terminal, restore_on_close=True)
        self.terminal_widget.pack(fill='both', expand=True, padx=10, pady=5)

    def _refresh_term_combo(self):
        output, _ = self._run_cmd("lxc list --format csv -c n")
        if output:
            names = [n for n in output.strip().split('\n') if n]
            self.term_combo['values'] = names
            if names and not self.term_container_var.get():
                self.term_combo.current(0)

    def _connect_terminal(self):
        name = self.term_container_var.get()
        if not name:
            messagebox.showwarning("Brak wyboru", "Wybierz kontener.")
            return
        cmd = f"lxc exec {name} --force-interactive -- /bin/bash"
        self.terminal_widget.run_command(cmd)
        self.terminal_widget.focus_set()

    # ==================== ZAKŁADKA PLIKÓW (STYL WINSCP) ====================

    def _setup_files_tab(self):
        # Zmienne do pokazywania ukrytych plików
        self.show_hidden_host = tk.BooleanVar(value=False)
        self.show_hidden_container = tk.BooleanVar(value=False)

        frame_top = ttk.Frame(self.tab_files)
        frame_top.pack(fill='x', padx=10, pady=5)

        ttk.Label(frame_top, text="Kontener:").pack(side='left')
        self.file_container_var = tk.StringVar()
        self.file_combo = ttk.Combobox(frame_top, textvariable=self.file_container_var, state='readonly')
        self.file_combo.pack(side='left', padx=5, fill='x', expand=True)
        self.file_combo.bind('<<ComboboxSelected>>', lambda e: self._refresh_container_files())

        ttk.Button(frame_top, text="Odśwież kontener", command=self._refresh_container_files).pack(side='left', padx=5)

        main_pane = ttk.PanedWindow(self.tab_files, orient='horizontal')
        main_pane.pack(fill='both', expand=True, padx=10, pady=5)

        # ---- LEWY PANEL: HOST ----
        left_frame = ttk.LabelFrame(main_pane, text="HOST (Twój komputer)")
        main_pane.add(left_frame, weight=1)

        left_nav = ttk.Frame(left_frame)
        left_nav.pack(fill='x', padx=5, pady=2)

        self.host_path_var = tk.StringVar(value=os.path.expanduser("~"))
        ttk.Entry(left_nav, textvariable=self.host_path_var).pack(side='left', fill='x', expand=True, padx=2)
        ttk.Button(left_nav, text="↑", width=3, command=self._host_go_up).pack(side='left', padx=2)
        ttk.Button(left_nav, text="Odśwież", command=self._refresh_host_files).pack(side='left', padx=2)
        ttk.Checkbutton(left_nav, text="Pokaż ukryte", variable=self.show_hidden_host,
                        command=self._refresh_host_files).pack(side='left', padx=5)

        self.host_tree = ttk.Treeview(left_frame, columns=('size', 'type'), show='tree headings')
        self.host_tree.heading('#0', text='Nazwa')
        self.host_tree.heading('size', text='Rozmiar')
        self.host_tree.heading('type', text='Typ')
        self.host_tree.column('#0', width=250)
        self.host_tree.column('size', width=80, anchor='e')
        self.host_tree.column('type', width=60)
        self.host_tree.pack(fill='both', expand=True, side='left', padx=5, pady=5)

        host_scroll = ttk.Scrollbar(left_frame, orient="vertical", command=self.host_tree.yview)
        host_scroll.pack(side='right', fill='y')
        self.host_tree.configure(yscrollcommand=host_scroll.set)

        self.host_tree.bind('<Double-1>', self._on_host_double_click)
        self.host_tree.bind('<Button-3>', self._on_host_right_click)

        # ---- ŚRODEK: PRZYCISKI ----
        center_frame = ttk.Frame(main_pane)
        main_pane.add(center_frame, weight=0)

        ttk.Label(center_frame, text="").pack(pady=20)
        ttk.Button(center_frame, text="WYŚLIJ →", command=self._push_selected_to_container, width=12).pack(pady=5)
        ttk.Button(center_frame, text="← POBIERZ", command=self._pull_selected_from_container, width=12).pack(pady=5)
        ttk.Separator(center_frame, orient='horizontal').pack(fill='x', pady=10)

        # ---- PRAWY PANEL: KONTENER ----
        right_frame = ttk.LabelFrame(main_pane, text="KONTENER")
        main_pane.add(right_frame, weight=1)

        right_nav = ttk.Frame(right_frame)
        right_nav.pack(fill='x', padx=5, pady=2)

        self.container_path_var = tk.StringVar(value="/root")
        ttk.Entry(right_nav, textvariable=self.container_path_var).pack(side='left', fill='x', expand=True, padx=2)
        ttk.Button(right_nav, text="↑", width=3, command=self._container_go_up).pack(side='left', padx=2)
        ttk.Button(right_nav, text="Odśwież", command=self._refresh_container_files).pack(side='left', padx=2)
        ttk.Checkbutton(right_nav, text="Pokaż ukryte", variable=self.show_hidden_container,
                        command=self._refresh_container_files).pack(side='left', padx=5)

        self.container_tree = ttk.Treeview(right_frame, columns=('size', 'type'), show='tree headings')
        self.container_tree.heading('#0', text='Nazwa')
        self.container_tree.heading('size', text='Rozmiar')
        self.container_tree.heading('type', text='Typ')
        self.container_tree.column('#0', width=250)
        self.container_tree.column('size', width=80, anchor='e')
        self.container_tree.column('type', width=60)
        self.container_tree.pack(fill='both', expand=True, side='left', padx=5, pady=5)

        cont_scroll = ttk.Scrollbar(right_frame, orient="vertical", command=self.container_tree.yview)
        cont_scroll.pack(side='right', fill='y')
        self.container_tree.configure(yscrollcommand=cont_scroll.set)

        self.container_tree.bind('<Double-1>', self._on_container_double_click_files)
        self.container_tree.bind('<Button-3>', self._on_container_right_click)

        self.host_menu = tk.Menu(self.root, tearoff=0)
        self.host_menu.add_command(label="Otwórz w menedżerze plików", command=self._open_host_in_filemanager)
        self.host_menu.add_separator()
        self.host_menu.add_command(label="🗑 Usuń", command=self._delete_host_selected)

        self.container_menu = tk.Menu(self.root, tearoff=0)
        self.container_menu.add_command(label="📝 Edytuj (nano)", command=self._edit_container_file)
        self.container_menu.add_separator()
        self.container_menu.add_command(label="WYŚLIJ do kontenera", command=self._push_selected_to_container)
        self.container_menu.add_command(label="POBIERZ na hosta", command=self._pull_selected_from_container)
        self.container_menu.add_separator()
        self.container_menu.add_command(label="🗑 Usuń", command=self._delete_container_selected)

        self._refresh_host_files()

    def _refresh_file_combo(self):
        """Wypełnia combobox w zakładce Pliki listą kontenerów."""
        output, _ = self._run_cmd("lxc list --format csv -c n")
        if output:
            names = [n for n in output.strip().split('\n') if n]
            self.file_combo['values'] = names
            if names and not self.file_container_var.get():
                self.file_combo.current(0)
                self.root.after(100, self._refresh_container_files)

    # ---- Operacje na plikach hosta ----

    def _refresh_host_files(self):
        for i in self.host_tree.get_children():
            self.host_tree.delete(i)

        path = self.host_path_var.get()
        if not os.path.isdir(path):
            path = os.path.expanduser("~")
            self.host_path_var.set(path)

        try:
            entries = os.listdir(path)
        except PermissionError:
            messagebox.showerror("Błąd", f"Brak dostępu do katalogu: {path}")
            return

        dirs = []
        files = []
        show_hidden = self.show_hidden_host.get()

        for name in entries:
            if not show_hidden and name.startswith('.'):
                continue
            full = os.path.join(path, name)
            try:
                if os.path.isdir(full):
                    dirs.append((name, full))
                else:
                    files.append((name, full))
            except Exception:
                pass

        # Sortuj alfabetycznie (bez względu na wielkość liter)
        dirs.sort(key=lambda x: x[0].lower())
        files.sort(key=lambda x: x[0].lower())

        # Najpierw katalogi
        for name, full in dirs:
            icon = "📁 "
            try:
                self.host_tree.insert('', 'end', text=icon + name, values=("", "Katalog"), tags=('dir',))
            except Exception:
                pass

        # Potem pliki
        for name, full in files:
            icon = "📄 "
            try:
                size = self._format_size(os.path.getsize(full))
            except Exception:
                size = ""
            self.host_tree.insert('', 'end', text=icon + name, values=(size, "Plik"), tags=('file',))

    def _on_host_double_click(self, event):
        selected = self.host_tree.selection()
        if not selected:
            return
        name = self.host_tree.item(selected[0], 'text').replace("📁 ", "").replace("📄 ", "")
        full = os.path.join(self.host_path_var.get(), name)
        if os.path.isdir(full):
            self.host_path_var.set(full)
            self._refresh_host_files()

    def _host_go_up(self):
        current = self.host_path_var.get()
        parent = os.path.dirname(current.rstrip('/'))
        if parent and os.path.isdir(parent):
            self.host_path_var.set(parent)
            self._refresh_host_files()

    def _on_host_right_click(self, event):
        row_id = self.host_tree.identify_row(event.y)
        if row_id:
            self.host_tree.selection_set(row_id)
            self.host_menu.tk_popup(event.x_root, event.y_root)

    def _open_host_in_filemanager(self):
        selected = self.host_tree.selection()
        if not selected:
            return
        name = self.host_tree.item(selected[0], 'text').replace("📁 ", "").replace("📄 ", "")
        full = os.path.join(self.host_path_var.get(), name)
        try:
            subprocess.Popen(["xdg-open", full])
        except Exception as e:
            messagebox.showerror("Błąd", f"Nie udało się otworzyć: {e}")

    def _delete_host_selected(self):
        selected = self.host_tree.selection()
        if not selected:
            return
        name = self.host_tree.item(selected[0], 'text').replace("📁 ", "").replace("📄 ", "")
        full = os.path.join(self.host_path_var.get(), name)
        if messagebox.askyesno("Potwierdź", f"Usunąć {full}?"):
            try:
                if os.path.isdir(full):
                    import shutil
                    shutil.rmtree(full)
                else:
                    os.remove(full)
                self._refresh_host_files()
            except Exception as e:
                messagebox.showerror("Błąd", f"Nie udało się usunąć: {e}")

    # ---- Operacje na plikach kontenera ----

    def _refresh_container_files(self):
        for i in self.container_tree.get_children():
            self.container_tree.delete(i)

        container = self.file_container_var.get()
        if not container:
            return

        path = self.container_path_var.get() or "/root"

        check = f"lxc exec {container} -- test -d '{path}'"
        if subprocess.run(check, shell=True, capture_output=True).returncode != 0:
            self.container_path_var.set("/")
            path = "/"

        cmd = f"lxc exec {container} -- ls -la '{path}' 2>/dev/null"
        output, err = self._run_cmd(cmd)
        if not output:
            return

        dirs = []
        files = []
        show_hidden = self.show_hidden_container.get()

        for line in output.strip().split('\n'):
            if not line or line.startswith('total'):
                continue
            parts = line.split(maxsplit=8)
            if len(parts) < 9:
                continue
            perms = parts[0]
            size = parts[4]
            name = parts[8]

            if name in ('.', '..'):
                continue
            if not show_hidden and name.startswith('.'):
                continue

            is_dir = perms.startswith('d')
            try:
                human_size = self._format_size(int(size)) if not is_dir else ""
            except ValueError:
                human_size = ""

            if is_dir:
                dirs.append(name)
            else:
                files.append((name, human_size))

        # Sortuj alfabetycznie (bez względu na wielkość liter)
        dirs.sort(key=lambda x: x.lower())
        files.sort(key=lambda x: x[0].lower())

        # Najpierw katalogi
        for name in dirs:
            icon = "📁 "
            self.container_tree.insert('', 'end', text=icon + name, values=("", "Katalog"), tags=('dir',))

        # Potem pliki
        for name, size in files:
            icon = "📄 "
            self.container_tree.insert('', 'end', text=icon + name, values=(size, "Plik"), tags=('file',))

    def _on_container_double_click_files(self, event):
        selected = self.container_tree.selection()
        if not selected:
            return
        name = self.container_tree.item(selected[0], 'text').replace("📁 ", "").replace("📄 ", "")
        typ = self.container_tree.item(selected[0], 'values')[1]
        if typ == "Katalog":
            new_path = os.path.join(self.container_path_var.get(), name)
            self.container_path_var.set(new_path)
            self._refresh_container_files()

    def _container_go_up(self):
        current = self.container_path_var.get().rstrip('/')
        parent = os.path.dirname(current) or "/"
        self.container_path_var.set(parent)
        self._refresh_container_files()

    def _on_container_right_click(self, event):
        row_id = self.container_tree.identify_row(event.y)
        if row_id:
            self.container_tree.selection_set(row_id)
            self.container_menu.tk_popup(event.x_root, event.y_root)

    def _edit_container_file(self):
        """Otwiera plik z kontenera w edytorze nano na hoście."""
        selected = self.container_tree.selection()
        if not selected:
            messagebox.showwarning("Brak wyboru", "Zaznacz plik w panelu KONTENER.")
            return

        name = self.container_tree.item(selected[0], 'text').replace("📁 ", "").replace("📄 ", "")
        typ = self.container_tree.item(selected[0], 'values')[1]

        if typ == "Katalog":
            messagebox.showwarning("Nie można edytować", "Zaznaczony element to katalog, nie plik.")
            return

        container = self.file_container_var.get()
        if not container:
            messagebox.showwarning("Brak kontenera", "Wybierz kontener.")
            return

        full_path = os.path.join(self.container_path_var.get(), name)

        # Sprawdź, czy plik istnieje
        check = f"lxc exec {container} -- test -f '{full_path}'"
        if subprocess.run(check, shell=True, capture_output=True).returncode != 0:
            messagebox.showerror("Błąd", f"Plik '{full_path}' nie istnieje w kontenerze.")
            return

        # Sprawdź, czy w kontenerze jest nano
        check_nano = f"lxc exec {container} -- which nano"
        if subprocess.run(check_nano, shell=True, capture_output=True).returncode != 0:
            if not messagebox.askyesno("Brak nano", "W kontenerze nie ma zainstalowanego nano. Zainstalować go teraz?"):
                return
            install = f"lxc exec {container} -- apt update && lxc exec {container} -- apt install -y nano"
            result = subprocess.run(install, shell=True, capture_output=True, text=True)
            if result.returncode != 0:
                messagebox.showerror("Błąd", f"Nie udało się zainstalować nano:\n{result.stderr}")
                return

        # Lista emulatorów terminala do wypróbowania
        terminal_cmds = [
            ["x-terminal-emulator", "-e", "sg", "lxd", "-c", f"lxc exec {container} -- nano '{full_path}'; exec bash"],
            ["gnome-terminal", "--", "sg", "lxd", "-c", f"lxc exec {container} -- nano '{full_path}'; exec bash"],
            ["xfce4-terminal", "-e", "sg", "lxd", "-c", f"lxc exec {container} -- nano '{full_path}'; exec bash"],
            ["xterm", "-e", "sg", "lxd", "-c", f"lxc exec {container} -- nano '{full_path}'; exec bash"],
        ]

        opened = False
        for cmd in terminal_cmds:
            try:
                subprocess.Popen(cmd)
                opened = True
                break
            except FileNotFoundError:
                continue

        if not opened:
            messagebox.showerror("Błąd", "Nie znaleziono żadnego emulatora terminala (x-terminal-emulator, gnome-terminal, xfce4-terminal, xterm).")
    
    def _delete_container_selected(self):
        selected = self.container_tree.selection()
        if not selected:
            return
        name = self.container_tree.item(selected[0], 'text').replace("📁 ", "").replace("📄 ", "")
        typ = self.container_tree.item(selected[0], 'values')[1]
        container = self.file_container_var.get()
        full = os.path.join(self.container_path_var.get(), name)

        if not messagebox.askyesno("Potwierdź", f"Usunąć {full} z kontenera?"):
            return

        if typ == "Katalog":
            cmd = f"lxc exec {container} -- rm -rf '{full}'"
        else:
            cmd = f"lxc exec {container} -- rm -f '{full}'"
        self._run_cmd(cmd)
        self._refresh_container_files()

    # ---- Przesyłanie między panelami ----

    def _push_selected_to_container(self):
        selected = self.host_tree.selection()
        if not selected:
            messagebox.showwarning("Brak wyboru", "Zaznacz plik lub katalog w panelu HOST.")
            return

        name = self.host_tree.item(selected[0], 'text').replace("📁 ", "").replace("📄 ", "")
        source = os.path.join(self.host_path_var.get(), name)
        container = self.file_container_var.get()
        dest_dir = self.container_path_var.get()

        if not container:
            messagebox.showwarning("Brak kontenera", "Wybierz kontener.")
            return

        recursive_flag = "-r " if os.path.isdir(source) else ""
        dest = f"{dest_dir.rstrip('/')}/"
        cmd = f"lxc file push {recursive_flag}'{source}' {container}{dest}"

        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            messagebox.showinfo("Sukces", f"Wysłano {name} do {container}:{dest_dir}")
            self._refresh_container_files()
        else:
            messagebox.showerror("Błąd", f"Nie udało się wysłać:\n{result.stderr}")

    def _pull_selected_from_container(self):
        selected = self.container_tree.selection()
        if not selected:
            messagebox.showwarning("Brak wyboru", "Zaznacz plik lub katalog w panelu KONTENER.")
            return

        name = self.container_tree.item(selected[0], 'text').replace("📁 ", "").replace("📄 ", "")
        typ = self.container_tree.item(selected[0], 'values')[1]
        container = self.file_container_var.get()
        source = os.path.join(self.container_path_var.get(), name)
        dest_dir = self.host_path_var.get()

        if not container:
            messagebox.showwarning("Brak kontenera", "Wybierz kontener.")
            return

        recursive_flag = "-r " if typ == "Katalog" else ""
        cmd = f"lxc file pull {recursive_flag}{container}{source} '{dest_dir}'"

        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if result.returncode == 0:
            messagebox.showinfo("Sukces", f"Pobrano {name} do {dest_dir}")
            self._refresh_host_files()
        else:
            messagebox.showerror("Błąd", f"Nie udało się pobrać:\n{result.stderr}")

    # ---- Pomocnicze ----

    def _format_size(self, size_bytes):
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024
        return f"{size_bytes:.1f} PB"

    # ==================== ZAKŁADKA ZASOBÓW ====================

    def _setup_resources_tab(self):
        frame_top = ttk.Frame(self.tab_resources)
        frame_top.pack(fill='x', padx=10, pady=10)

        ttk.Label(frame_top, text="Kontener:").pack(side='left')
        self.res_container_var = tk.StringVar()
        self.res_combo = ttk.Combobox(frame_top, textvariable=self.res_container_var, state='readonly')
        self.res_combo.pack(side='left', padx=5, fill='x', expand=True)
        self.res_combo.bind('<<ComboboxSelected>>', lambda e: self._load_resources())

        ttk.Button(frame_top, text="Odśwież dane", command=self._load_resources).pack(side='left', padx=5)

        frame_usage = ttk.LabelFrame(self.tab_resources, text="Bieżące zużycie")
        frame_usage.pack(fill='x', padx=10, pady=5)

        self.usage_text = tk.Text(frame_usage, height=8, wrap='word', state='disabled')
        self.usage_text.pack(fill='x', padx=5, pady=5)

        frame_limits = ttk.LabelFrame(self.tab_resources, text="Limity")
        frame_limits.pack(fill='x', padx=10, pady=5)

        row_ram = ttk.Frame(frame_limits)
        row_ram.pack(fill='x', padx=5, pady=3)
        ttk.Label(row_ram, text="Limit RAM (np. 2GiB):", width=25).pack(side='left')
        self.ram_limit_var = tk.StringVar()
        ttk.Entry(row_ram, textvariable=self.ram_limit_var, width=20).pack(side='left', padx=5)
        ttk.Button(row_ram, text="Zastosuj", command=self._apply_ram_limit).pack(side='left', padx=5)

        row_disk = ttk.Frame(frame_limits)
        row_disk.pack(fill='x', padx=5, pady=3)
        ttk.Label(row_disk, text="Limit dysku (np. 20GiB):", width=25).pack(side='left')
        self.disk_limit_var = tk.StringVar()
        ttk.Entry(row_disk, textvariable=self.disk_limit_var, width=20).pack(side='left', padx=5)
        ttk.Button(row_disk, text="Zastosuj", command=self._apply_disk_limit).pack(side='left', padx=5)

        row_cpu = ttk.Frame(frame_limits)
        row_cpu.pack(fill='x', padx=5, pady=3)
        ttk.Label(row_cpu, text="Limit CPU (np. 2):", width=25).pack(side='left')
        self.cpu_limit_var = tk.StringVar()
        ttk.Entry(row_cpu, textvariable=self.cpu_limit_var, width=20).pack(side='left', padx=5)
        ttk.Button(row_cpu, text="Zastosuj", command=self._apply_cpu_limit).pack(side='left', padx=5)

    def _refresh_resources_combo(self):
        output, _ = self._run_cmd("lxc list --format csv -c n")
        if output:
            names = [n for n in output.strip().split('\n') if n]
            self.res_combo['values'] = names
            if names and not self.res_container_var.get():
                self.res_combo.current(0)
                self._load_resources()

    def _load_resources(self):
        name = self.res_container_var.get()
        if not name:
            return

        info_out, info_err = self._run_cmd(f"lxc info {name}")
        config_out, config_err = self._run_cmd(f"lxc config show {name}")
        storage_out, _ = self._run_cmd(f"lxc storage info default")

        text = ""
        if info_err:
            text += f"Błąd lxc info: {info_err}\n"
        else:
            for line in info_out.split('\n'):
                line_lower = line.lower()
                if any(k in line_lower for k in ['memory', 'disk', 'cpu', 'processes', 'status', 'ipv4', 'ipv6']):
                    text += line.strip() + "\n"

        text += "\n--- Limity (config) ---\n"
        if config_err:
            text += f"Błąd lxc config show: {config_err}\n"
        else:
            for line in config_out.split('\n'):
                stripped = line.strip()
                if any(k in stripped for k in ['limits.memory', 'limits.cpu', 'limits.disk', 'size', 'limits.read', 'limits.write']):
                    text += stripped + "\n"

        text += "\n--- Storage ---\n"
        if storage_out:
            for line in storage_out.split('\n'):
                if any(k in line.lower() for k in ['space', 'used', 'total', 'name', 'driver']):
                    text += line.strip() + "\n"

        self.usage_text.config(state='normal')
        self.usage_text.delete('1.0', tk.END)
        self.usage_text.insert('1.0', text)
        self.usage_text.config(state='disabled')

        self._fill_limit_fields(config_out or "")

    def _fill_limit_fields(self, config_text):
        ram = re.search(r'limits\.memory:\s*(\S+)', config_text)
        if ram:
            self.ram_limit_var.set(ram.group(1))
        else:
            self.ram_limit_var.set("")

        cpu = re.search(r'limits\.cpu:\s*(\S+)', config_text)
        if cpu:
            self.cpu_limit_var.set(cpu.group(1))
        else:
            self.cpu_limit_var.set("")

        disk = re.search(r'size:\s*(\S+)', config_text)
        if disk:
            self.disk_limit_var.set(disk.group(1))
        else:
            self.disk_limit_var.set("")

    def _apply_ram_limit(self):
        name = self.res_container_var.get()
        value = self.ram_limit_var.get().strip()
        if not name:
            messagebox.showwarning("Brak wyboru", "Wybierz kontener.")
            return
        if not value:
            self._run_cmd(f"lxc config unset {name} limits.memory")
        else:
            self._run_cmd(f"lxc config set {name} limits.memory {value}")
        self._load_resources()

    def _apply_disk_limit(self):
        name = self.res_container_var.get()
        value = self.disk_limit_var.get().strip()
        if not name:
            messagebox.showwarning("Brak wyboru", "Wybierz kontener.")
            return
        if not value:
            messagebox.showinfo("Informacja", "Aby usunąć limit dysku, użyj terminala (lxc config device unset).")
            return
        self._run_cmd(f"lxc config device set {name} root size={value}")
        self._load_resources()

    def _apply_cpu_limit(self):
        name = self.res_container_var.get()
        value = self.cpu_limit_var.get().strip()
        if not name:
            messagebox.showwarning("Brak wyboru", "Wybierz kontener.")
            return
        if not value:
            self._run_cmd(f"lxc config unset {name} limits.cpu")
        else:
            self._run_cmd(f"lxc config set {name} limits.cpu {value}")
        self._load_resources()


if __name__ == "__main__":
    root = tk.Tk()
    app = LXDClientGUI(root)
    root.mainloop()