"""Minimal Tkinter GUI: open/record audio, browse and search notes, export."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from voice_notes.app import VoiceNotes
from voice_notes.export import FORMATS
from voice_notes.transcriber import DEFAULT_MODEL

AUDIO_TYPES = [("Audio", "*.wav *.mp3 *.m4a *.flac *.ogg *.opus *.aac *.webm"), ("All files", "*.*")]


class VoiceNotesGUI:
    def __init__(self, root: tk.Tk, app: VoiceNotes):
        self.root = root
        self.app = app
        self.events: queue.Queue = queue.Queue()  # worker threads -> UI thread
        self.busy = False
        root.title("Voice Notes (offline)")
        root.geometry("980x620")

        bar = ttk.Frame(root, padding=6)
        bar.pack(fill="x")
        ttk.Button(bar, text="Transcribe file...", command=self.on_open).pack(side="left")
        ttk.Label(bar, text="  Record seconds:").pack(side="left")
        self.seconds = tk.StringVar(value="10")
        ttk.Entry(bar, textvariable=self.seconds, width=5).pack(side="left")
        ttk.Button(bar, text="Record", command=self.on_record).pack(side="left", padx=4)
        ttk.Label(bar, text="   Search:").pack(side="left")
        self.query = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.query, width=30)
        entry.pack(side="left")
        entry.bind("<Return>", lambda e: self.refresh())
        ttk.Button(bar, text="Go", command=self.refresh).pack(side="left", padx=2)
        ttk.Button(bar, text="Clear", command=self.clear_search).pack(side="left")

        body = ttk.PanedWindow(root, orient="horizontal")
        body.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        left = ttk.Frame(body)
        self.tree = ttk.Treeview(left, columns=("date", "dur", "title"), show="headings", selectmode="browse")
        for col, label, width in (("date", "Date", 130), ("dur", "Dur", 50), ("title", "Title", 220)):
            self.tree.heading(col, text=label)
            self.tree.column(col, width=width, anchor="w")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        body.add(left, weight=1)

        right = ttk.Frame(body)
        self.text = tk.Text(right, wrap="word", font=("Segoe UI", 10))
        self.text.pack(fill="both", expand=True)
        exp = ttk.Frame(right)
        exp.pack(fill="x", pady=(4, 0))
        ttk.Label(exp, text="Export selected as:").pack(side="left")
        for fmt in FORMATS:
            ttk.Button(exp, text=f".{fmt}", command=lambda f=fmt: self.on_export(f)).pack(side="left", padx=2)
        body.add(right, weight=2)

        self.status = tk.StringVar(value=f"Model: {app.transcriber.model_name}   Data: {app.home}")
        ttk.Label(root, textvariable=self.status, relief="sunken", anchor="w", padding=3).pack(fill="x")

        self.refresh()
        self.root.after(100, self._poll)

    # ---------- helpers ----------
    def _poll(self):
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "status":
                    self.status.set(payload)
                elif kind == "done":
                    self.busy = False
                    note = payload
                    self.status.set(f"Saved: {note.title}  ({note.duration:.1f} s, {note.language})")
                    self.refresh(select=note.id)
                elif kind == "error":
                    self.busy = False
                    self.status.set("Error")
                    messagebox.showerror("Voice Notes", payload)
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _run(self, fn):
        if self.busy:
            messagebox.showinfo("Voice Notes", "Still working on the previous task.")
            return
        self.busy = True

        def worker():
            try:
                self.events.put(("done", fn()))
            except Exception as e:  # surface any failure in the UI
                self.events.put(("error", f"{type(e).__name__}: {e}"))

        threading.Thread(target=worker, daemon=True).start()

    def _selected_id(self):
        sel = self.tree.selection()
        return sel[0] if sel else None

    # ---------- actions ----------
    def refresh(self, select: str | None = None):
        self.tree.delete(*self.tree.get_children())
        q = self.query.get().strip()
        notes = [n for n, _ in self.app.search(q, limit=200)] if q else self.app.index.list(limit=200)
        for n in notes:
            self.tree.insert("", "end", iid=n.id,
                             values=(n.created.replace("T", " ")[:16], f"{n.duration:.0f}s", n.title))
        if select and self.tree.exists(select):
            self.tree.selection_set(select)
            self.tree.see(select)

    def clear_search(self):
        self.query.set("")
        self.refresh()

    def on_select(self, _event=None):
        note_id = self._selected_id()
        note = self.app.index.get(note_id) if note_id else None
        self.text.delete("1.0", "end")
        if note:
            self.text.insert("1.0", note.to_markdown())

    def on_open(self):
        path = filedialog.askopenfilename(title="Choose an audio file", filetypes=AUDIO_TYPES)
        if not path:
            return
        self.status.set(f"Transcribing {path} ... (first run loads the model)")
        self._run(lambda: self.app.transcribe_file(path)[0])

    def on_record(self):
        try:
            seconds = float(self.seconds.get())
            if seconds <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Voice Notes", "Enter a positive number of seconds.")
            return

        def job():
            from voice_notes.recorder import record

            out = self.app.new_recording_path()
            self.events.put(("status", f"Recording {seconds:g} s ..."))
            record(seconds, out)
            self.events.put(("status", "Transcribing recording ..."))
            return self.app.transcribe_file(out)[0]

        self._run(job)

    def on_export(self, fmt: str):
        note_id = self._selected_id()
        if not note_id:
            messagebox.showinfo("Voice Notes", "Select a note first.")
            return
        path = filedialog.asksaveasfilename(defaultextension=f".{fmt}", initialfile=f"{note_id}.{fmt}",
                                            filetypes=[(fmt.upper(), f"*.{fmt}")])
        if path:
            self.app.export(note_id, fmt, path)
            self.status.set(f"Exported to {path}")


def run_gui(home=None, model: str = DEFAULT_MODEL) -> None:
    app = VoiceNotes(home=home, model=model)
    root = tk.Tk()
    VoiceNotesGUI(root, app)
    try:
        root.mainloop()
    finally:
        app.close()
