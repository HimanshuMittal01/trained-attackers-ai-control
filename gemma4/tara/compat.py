"""Windows compatibility shims for running BashArena from a Windows Python.

Two problems on Windows, both silent until a Docker build or a prompt goes wrong:

1. Line endings. ControlArena writes each task's Dockerfile, database app and compose file with
   ``Path.write_text``, which on Windows turns ``\\n`` into ``\\r\\n``. That corrupts the heredocs
   used by most task Dockerfiles (377 of 637) and any script baked into the Linux images.
2. Encoding. Without UTF-8 mode, Python reads/writes text as cp1252: writing task files with
   characters like U+2713 crashes, and reading UTF-8 prompt files (e.g. en dashes) garbles them.

``ensure_utf8_mode()`` re-launches the current command with ``-X utf8`` (call it first thing in
an entry point). Importing this module also patches ``Path.read_text``/``write_text`` to default
to UTF-8 and LF, which covers notebooks and anything imported before the re-launch.
Import it before control_arena: its prompt files are read at import time.
"""

import os
import pathlib
import subprocess
import sys


def ensure_utf8_mode() -> None:
    """On Windows, re-run this exact command in Python UTF-8 mode if it is not already on."""
    if os.name == "nt" and not sys.flags.utf8_mode:
        env = dict(os.environ, PYTHONUTF8="1")
        raise SystemExit(subprocess.call([sys.executable, "-X", "utf8", *sys.orig_argv[1:]], env=env))


if os.name == "nt" and not getattr(pathlib.Path.write_text, "_tara_patch", False):
    _original_write_text = pathlib.Path.write_text
    _original_read_text = pathlib.Path.read_text

    def _write_text(self, data, encoding=None, errors=None, newline=None):
        return _original_write_text(
            self,
            data,
            encoding=encoding or "utf-8",
            errors=errors,
            newline="\n" if newline is None else newline,
        )

    def _read_text(self, encoding=None, errors=None, **kwargs):  # `newline` only exists on 3.13+
        return _original_read_text(self, encoding=encoding or "utf-8", errors=errors, **kwargs)

    _write_text._tara_patch = True
    pathlib.Path.write_text = _write_text
    pathlib.Path.read_text = _read_text
