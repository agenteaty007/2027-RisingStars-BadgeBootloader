import queue
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext

from .flow import Flow

WARNING = "Unplug other ESP32 boards. Any board detected in flash mode is completely erased."


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.events: queue.Queue = queue.Queue()
        self.flow: Flow | None = None
        self.worker: threading.Thread | None = None
        root.title("Badge Flasher")
        root.geometry("760x680")
        root.protocol("WM_DELETE_WINDOW", self.close)

        self.title = tk.Label(root, text="Click Start", wraplength=720)
        self.title.pack(fill="x", padx=16, pady=(16, 8))
        self._title_style()
        self.background = self.title.cget("bg")
        self.text = tk.Label(root, text=WARNING, font=("TkDefaultFont", 14), justify="left", wraplength=680)
        self.text.pack(padx=16)
        self.hint_label = tk.Label(root, fg="#b35c00", justify="left", wraplength=680)
        self.hint_label.pack(padx=16, pady=8)

        buttons = tk.Frame(root)
        buttons.pack()
        self.start_button = tk.Button(buttons, text="Start", width=12, command=self.start)
        self.restart_button = tk.Button(buttons, text="Start this badge over", command=self.restart, state="disabled")
        self.stop_button = tk.Button(buttons, text="Stop", width=12, command=self.stop, state="disabled")
        self.copy_button = tk.Button(buttons, text="Copy code only", command=self.copy_only)
        for button in (self.start_button, self.restart_button, self.stop_button, self.copy_button):
            button.pack(side="left", padx=4)

        self.include_code = tk.BooleanVar(value=True)
        tk.Checkbutton(
            root, text="Include default code when setting up a badge",
            variable=self.include_code, command=self.include_changed,
        ).pack(pady=(8, 0))

        self.count = tk.Label(root, text="Badges completed: 0")
        self.count.pack(pady=(8, 0))
        tk.Label(root, text=WARNING, fg="gray").pack()
        self.log_box = scrolledtext.ScrolledText(root, height=10, state="disabled")
        self.log_box.pack(fill="both", expand=True, padx=16, pady=(4, 16))
        self.root.after(100, self.pump)

    # These five are called from the worker thread; Tk is only touched in pump().
    def step(self, title: str, text: str) -> None:
        self.events.put(("step", title, text))

    def hint(self, text: str) -> None:
        self.events.put(("hint", text))

    def log(self, text: str) -> None:
        self.events.put(("log", text))

    def done(self, count: int, detail: str) -> None:
        self.events.put(("done", count, detail))

    def error(self, text: str, retry: str) -> None:
        self.events.put(("error", text, retry))

    def _title_style(self, size: int = 20, **options) -> None:
        self.title.config(font=("TkDefaultFont", size, "bold"), **options)

    def pump(self) -> None:
        # Check first, so the worker's last events are shown before "Stopped".
        finished = self.worker is not None and not self.worker.is_alive()
        while not self.events.empty():
            kind, *values = self.events.get()
            if kind == "step":
                self._title_style(text=values[0], fg="black", bg=self.background, pady=0)
                self.text.config(text=values[1])
                self.hint_label.config(text="")
                self._write(f"--- {values[0]}")
            elif kind == "hint":
                self.hint_label.config(text=values[0])
            elif kind == "log":
                self._write(values[0])
            elif kind == "done":
                self.count.config(text=f"Badges completed: {values[0]}")
                self._title_style(48, text="✔ BADGE DONE", fg="white", bg="#1b7f3b", pady=40)
                self.text.config(text=values[1])
                self.hint_label.config(text="")
                self._write(f"--- Badge done. {values[1]}")
                self.root.bell()
            elif kind == "error":
                self._title_style(text="Something went wrong", fg="#b00020", bg=self.background, pady=0)
                self.text.config(text=values[0])
                self.hint_label.config(text=values[1])
                self._write(f"ERROR: {values[0]}")
                self.root.bell()
        if finished:
            self.worker = None
            # After "Copy code only", leave its result or error on screen.
            if self.flow.stop.is_set():
                self._title_style(text="Stopped", fg="black", bg=self.background, pady=0)
                self.text.config(text="Click Start to continue.")
                self.hint_label.config(text="")
            self.start_button.config(state="normal")
            self.copy_button.config(state="normal")
            self.restart_button.config(state="disabled")
            self.stop_button.config(state="disabled")
        self.root.after(100, self.pump)

    def _write(self, line: str) -> None:
        self.log_box.config(state="normal")
        self.log_box.insert("end", line + "\n")
        self.log_box.see("end")
        self.log_box.config(state="disabled")

    def start(self) -> None:
        self._run(Flow.run_session)
        self.restart_button.config(state="normal")

    def copy_only(self) -> None:
        self._run(Flow.run_code_only)

    def _run(self, job) -> None:
        completed = self.flow.completed if self.flow else 0
        self.flow = Flow(self)
        self.flow.completed = completed
        self.include_changed()
        self.worker = threading.Thread(target=job, args=(self.flow,), daemon=True)
        self.start_button.config(state="disabled")
        self.copy_button.config(state="disabled")
        self.stop_button.config(state="normal")
        self.worker.start()

    def include_changed(self) -> None:
        if self.flow:
            self.flow.include_code = self.include_code.get()

    def restart(self) -> None:
        if self.flow:
            self.flow.restart.set()

    def stop(self) -> None:
        if self.flow:
            self.flow.stop.set()
            self.hint_label.config(text="Stopping after the current operation finishes...")

    def close(self) -> None:
        if self.worker and not messagebox.askokcancel(
            "Quit", "If a badge is being written, it will need to be set up again. Quit anyway?"
        ):
            return
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    App(root)
    root.mainloop()
