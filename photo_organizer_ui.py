"""Native Tk desktop window for Photo Organizer."""

from pathlib import Path
from queue import Empty, SimpleQueue
import sys
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from photo_organizer import organize_photos


class PhotoOrganizerWindow:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.source = tk.StringVar(root)
        self.destination = tk.StringVar(root)
        self.mode = tk.StringVar(root, "copy")
        self.status = tk.StringVar(root, "Select the source and destination folders.")
        self.cancel = Event()
        self.messages = SimpleQueue()
        self.running = False
        self.closing = False
        self.controls = []

        root.title("Photo Organizer")
        root.minsize(600, 380)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        root.protocol("WM_DELETE_WINDOW", self.close)

        panel = ttk.Frame(root, padding=22)
        panel.grid(sticky="nsew")
        panel.columnconfigure(1, weight=1)
        panel.rowconfigure(5, weight=1)

        self.add_folder(panel, "Source folder", self.source, 0)
        self.add_folder(panel, "Destination", self.destination, 1)

        ttk.Label(panel, text="Action").grid(row=2, column=0, sticky="w", padx=(0, 12), pady=8)
        actions = ttk.Frame(panel)
        actions.grid(row=2, column=1, columnspan=2, sticky="w")
        for label, value in (("Copy (keep originals)", "copy"), ("Move", "move")):
            option = ttk.Radiobutton(actions, text=label, value=value, variable=self.mode)
            option.pack(side="left", padx=(0, 12))
            self.controls.append(option)

        self.progress = ttk.Progressbar(panel)
        self.progress.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(16, 8))
        ttk.Label(panel, textvariable=self.status, wraplength=540).grid(
            row=4, column=0, columnspan=3, sticky="w"
        )

        self.details = ScrolledText(panel, height=7, width=56, wrap="word", state="disabled")
        self.details.grid(row=5, column=0, columnspan=3, sticky="nsew", pady=(10, 14))

        buttons = ttk.Frame(panel)
        buttons.grid(row=6, column=0, columnspan=3, sticky="e")
        self.cancel_button = ttk.Button(buttons, text="Cancel", command=self.cancel_run, state="disabled")
        self.cancel_button.pack(side="left", padx=(0, 8))
        self.start_button = ttk.Button(buttons, text="Organize", command=self.start)
        self.start_button.pack(side="left")
        self.controls.append(self.start_button)

    def add_folder(self, panel, label, variable, row):
        ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=6)
        entry = ttk.Entry(panel, textvariable=variable)
        entry.grid(row=row, column=1, sticky="ew", padx=(0, 8), pady=6)
        browse = ttk.Button(panel, text="Browse…", command=lambda: self.browse(variable, label))
        browse.grid(row=row, column=2, sticky="e", pady=6)
        self.controls.extend((entry, browse))
        if row == 0:
            entry.focus_set()

    def browse(self, variable, label):
        current = variable.get().strip()
        initial = Path(current).expanduser() if current else Path.home()
        if not initial.is_dir():
            initial = initial.parent
        selected = filedialog.askdirectory(parent=self.root, title=label, initialdir=str(initial))
        if selected:
            variable.set(selected)

    def set_details(self, text):
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", text)
        self.details.configure(state="disabled")

    def start(self):
        if self.running:
            return
        source = self.source.get().strip().strip("'\"")
        destination = self.destination.get().strip().strip("'\"")
        if not source or not destination:
            self.status.set("Select both folders before organizing.")
            return

        copy = self.mode.get() == "copy"
        self.running = True
        self.cancel.clear()
        self.set_details("")
        self.status.set("Scanning the source folder…")
        for control in self.controls:
            control.state(["disabled"])
        self.cancel_button.state(["!disabled"])
        self.progress.configure(mode="indeterminate", value=0)
        self.progress.start()
        Thread(target=self.run, args=(source, destination, copy)).start()
        self.root.after(60, self.poll)

    def run(self, source, destination, copy):
        def report(done, total, path):
            self.messages.put(("progress", (done, total, path)))

        try:
            result = organize_photos(source, destination, copy=copy, progress=report, cancel=self.cancel)
        except Exception as error:
            self.messages.put(("error", str(error)))
        else:
            self.messages.put(("finished", (result.describe(copy), "\n".join(result.errors))))

    def poll(self):
        for _ in range(100):
            try:
                event, payload = self.messages.get_nowait()
            except Empty:
                break
            if event == "progress":
                done, total, path = payload
                if done == 0:
                    self.progress.stop()
                    self.progress.configure(mode="determinate", maximum=max(total, 1))
                self.progress.configure(value=done)
                if not self.cancel.is_set():
                    description = f"{done:,} of {total:,} files"
                    if path is not None:
                        description += f" · {path.name}"
                    self.status.set(description)
            elif event == "error":
                self.finish("Could not organize the files.", payload)
            else:
                self.finish(*payload)
        if self.running:
            self.root.after(60, self.poll)

    def finish(self, status, details):
        self.running = False
        self.progress.stop()
        self.status.set(status)
        self.set_details(details)
        for control in self.controls:
            control.state(["!disabled"])
        self.cancel_button.state(["disabled"])
        if self.closing:
            self.root.destroy()

    def cancel_run(self):
        self.cancel.set()
        self.cancel_button.state(["disabled"])
        self.status.set("Stopping after the current file…")

    def close(self):
        if not self.running:
            self.root.destroy()
        elif messagebox.askyesno(
            "Close Photo Organizer",
            "Stop after the current file and close the window?",
            parent=self.root,
        ):
            self.closing = True
            self.cancel_run()


def launch() -> int:
    try:
        root = tk.Tk()
    except tk.TclError as error:
        print(f"Could not open the desktop window: {error}. Try --cli.", file=sys.stderr)
        return 1
    PhotoOrganizerWindow(root)
    root.mainloop()
    return 0
