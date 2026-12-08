"""Command-line interface: transcribe, record, search, list, show, export, reindex, models, gui."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from voice_notes import __version__
from voice_notes.audio import SUPPORTED_EXTENSIONS
from voice_notes.export import FORMATS
from voice_notes.transcriber import DEFAULT_MODEL, MODEL_SIZES_MB, hf_cache_dir, model_is_cached


def _app(args, transcriber=None):
    from voice_notes.app import VoiceNotes

    return VoiceNotes(home=args.home, model=args.model, transcriber=transcriber)


def _print_note_summary(note, md_path, elapsed=None):
    print(f"Saved note {note.id}")
    print(f"  title:    {note.title}")
    print(f"  language: {note.language} (p={note.language_probability:.2f})")
    print(f"  duration: {note.duration:.1f} s" + (f", transcribed in {elapsed:.1f} s" if elapsed else ""))
    print(f"  tags:     {', '.join(note.tags) or '-'}")
    print(f"  file:     {md_path}")
    print()
    print(note.text)


def cmd_transcribe(args, transcriber=None) -> int:
    app = _app(args, transcriber)
    status = 0
    try:
        for f in args.files:
            p = Path(f)
            if not p.exists():
                print(f"error: {p} not found", file=sys.stderr)
                status = 1
                continue
            if p.suffix.lower() not in SUPPORTED_EXTENSIONS:
                print(f"warning: {p.suffix} is not a known audio extension; trying anyway", file=sys.stderr)
            t0 = time.perf_counter()
            note, md_path = app.transcribe_file(p, language=args.language, title=args.title,
                                                tags=args.tag, vad_filter=args.vad)
            _print_note_summary(note, md_path, time.perf_counter() - t0)
    finally:
        app.close()
    return status


def cmd_record(args, transcriber=None, backend=None) -> int:
    from voice_notes.recorder import list_input_devices, record

    if args.list_devices:
        for i, name in list_input_devices(backend):
            print(f"{i:3d}  {name}")
        return 0
    app = _app(args, transcriber)
    try:
        out = Path(args.output) if args.output else app.new_recording_path()
        print(f"Recording {args.seconds:g} s from {'default device' if args.device is None else args.device} ...")
        record(args.seconds, out, device=args.device, backend=backend)
        print(f"Saved audio to {out}")
        if args.no_transcribe:
            return 0
        t0 = time.perf_counter()
        note, md_path = app.transcribe_file(out, language=args.language, title=args.title, tags=args.tag)
        _print_note_summary(note, md_path, time.perf_counter() - t0)
    finally:
        app.close()
    return 0


def cmd_search(args) -> int:
    app = _app(args)
    try:
        results = app.search(" ".join(args.query), tag=args.tag, limit=args.limit)
        if not results:
            print("No matches.")
            return 1
        for note, snippet in results:
            print(f"{note.id}  {note.title}")
            print(f"    {note.created.replace('T', ' ')} | {note.duration:.0f}s | tags: {', '.join(note.tags) or '-'}")
            print(f"    {snippet}")
    finally:
        app.close()
    return 0


def cmd_list(args) -> int:
    app = _app(args)
    try:
        notes = app.index.list(limit=args.limit)
        if not notes:
            print("No notes yet.")
        for n in notes:
            print(f"{n.id}  {n.duration:6.1f}s  {n.language}  {n.title}")
    finally:
        app.close()
    return 0


def cmd_show(args) -> int:
    app = _app(args)
    try:
        note = app.index.get(args.id)
        if note is None:
            print(f"error: no note {args.id!r}", file=sys.stderr)
            return 1
        print(note.to_markdown())
    finally:
        app.close()
    return 0


def cmd_export(args) -> int:
    app = _app(args)
    try:
        try:
            out = app.export(args.id, args.format, args.output)
        except KeyError as e:
            print(f"error: {e.args[0]}", file=sys.stderr)
            return 1
        print(f"Exported to {out}")
    finally:
        app.close()
    return 0


def cmd_reindex(args) -> int:
    app = _app(args)
    try:
        n = app.index.rebuild_from_dir(app.notes_dir)
        print(f"Indexed {n} note(s) from {app.notes_dir}")
    finally:
        app.close()
    return 0


def cmd_models(args) -> int:
    print(f"Model cache: {hf_cache_dir()}")
    print(f"Default model: {DEFAULT_MODEL}")
    for name, mb in MODEL_SIZES_MB.items():
        mark = "cached" if model_is_cached(name) else ""
        print(f"  {name:10s} ~{mb:5d} MB  {mark}")
    return 0


def cmd_gui(args) -> int:
    from voice_notes.gui import run_gui

    run_gui(home=args.home, model=args.model)
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", help="data folder (default: $VOICE_NOTES_HOME or ~/VoiceNotes)")
    common.add_argument("--model", default=DEFAULT_MODEL,
                        help=f"faster-whisper model size or local path (default: {DEFAULT_MODEL})")

    p = argparse.ArgumentParser(prog="voice-notes", description="Offline voice-to-text notes.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def note_opts(sp):
        sp.add_argument("--language", help="force a language code, e.g. en (default: auto-detect)")
        sp.add_argument("--title", help="note title (default: first sentence)")
        sp.add_argument("--tag", action="append", help="extra tag (repeatable)")

    t = sub.add_parser("transcribe", parents=[common], help="transcribe audio files into notes")
    t.add_argument("files", nargs="+", help="WAV/MP3/M4A/... files")
    t.add_argument("--vad", action="store_true", help="skip silence with the Silero VAD filter")
    note_opts(t)
    t.set_defaults(func=cmd_transcribe)

    r = sub.add_parser("record", parents=[common], help="record from the microphone, then transcribe")
    r.add_argument("--seconds", "-s", type=float, default=10.0, help="recording length (default 10)")
    r.add_argument("--device", type=int, help="input device index (see --list-devices)")
    r.add_argument("--output", "-o", help="where to save the WAV")
    r.add_argument("--no-transcribe", action="store_true", help="only save the audio")
    r.add_argument("--list-devices", action="store_true", help="list input devices and exit")
    note_opts(r)
    r.set_defaults(func=cmd_record)

    s = sub.add_parser("search", parents=[common], help="full-text search over notes")
    s.add_argument("query", nargs="*", default=[])
    s.add_argument("--tag", help="only notes with this tag")
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(func=cmd_search)

    ls = sub.add_parser("list", parents=[common], help="list recent notes")
    ls.add_argument("--limit", type=int, default=50)
    ls.set_defaults(func=cmd_list)

    sh = sub.add_parser("show", parents=[common], help="print a note as Markdown")
    sh.add_argument("id", help="note id (or a unique prefix)")
    sh.set_defaults(func=cmd_show)

    e = sub.add_parser("export", parents=[common], help="export a note to txt, md or srt")
    e.add_argument("id", help="note id (or a unique prefix)")
    e.add_argument("--format", "-f", choices=FORMATS, default="txt")
    e.add_argument("--output", "-o", help="output file (default: <id>.<format> in the current folder)")
    e.set_defaults(func=cmd_export)

    ri = sub.add_parser("reindex", parents=[common], help="rebuild the search index from the Markdown files")
    ri.set_defaults(func=cmd_reindex)

    m = sub.add_parser("models", parents=[common], help="show model sizes and which are cached")
    m.set_defaults(func=cmd_models)

    g = sub.add_parser("gui", parents=[common], help="open the Tkinter GUI")
    g.set_defaults(func=cmd_gui)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
