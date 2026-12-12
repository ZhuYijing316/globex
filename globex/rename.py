"""Dry-run batch rename/move engine with transactional rollback."""
import os
import re
import shutil
from dataclasses import dataclass

from .glob import glob_paths


class RenameError(Exception):
    pass


@dataclass
class RenamePlan:
    src: str          # absolute source path
    dst: str          # absolute destination path
    action: str = "rename"   # rename | move | copy | delete


class Renamer:
    """Build and execute a batch of file operations atomically.

    ``apply`` performs all operations; on any failure it rolls back the ones
    already completed. ``dry_run`` (default) only prints/plans.
    """

    def __init__(self, root, *, on_log=None):
        self.root = os.path.abspath(root)
        self.plans = []
        self.on_log = on_log or (lambda msg: None)

    def _log(self, msg):
        self.on_log(msg)

    # ---- plan builders --------------------------------------------------
    def add_pattern(self, pattern, template, *, recursive=True):
        """Map files matching *pattern* to *template* placeholders.

        Template placeholders: ``{name}`` (stem), ``{ext}``, ``{n}`` (index),
        ``{parent}``, and ``{g1}``... for regex capture groups when *pattern*
        is a regex starting with ``re:``.
        """
        regex = None
        if pattern.startswith("re:"):
            # Regex mode: enumerate every file under root and filter by regex.
            regex = re.compile(pattern[3:])
            files = glob_paths(self.root, "**/*", recursive_walk=recursive)
            files = [f for f in files if regex.search(f)]
        else:
            files = glob_paths(self.root, pattern, recursive_walk=recursive)
        for n, rel in enumerate(files, 1):
            src = os.path.join(self.root, rel.replace("/", os.sep))
            parent = os.path.dirname(rel)
            base = os.path.basename(rel)
            name, ext = os.path.splitext(base)
            values = {
                "name": name, "ext": ext, "n": n,
                "parent": parent.replace("/", os.sep),
            }
            if regex:
                m = regex.search(rel)
                if not m:
                    continue
                for gi, g in enumerate(m.groups(), 1):
                    values[f"g{gi}"] = g or ""
            dst_rel = template.format(**values)
            dst = os.path.join(self.root, dst_rel.replace("/", os.sep))
            self.plans.append(RenamePlan(src, dst))
        return self

    def add(self, src, dst, action="rename"):
        self.plans.append(RenamePlan(
            os.path.abspath(src), os.path.abspath(dst), action))
        return self

    def add_move(self, src, dstdir):
        src = os.path.abspath(src)
        dst = os.path.join(dstdir, os.path.basename(src))
        return self.add(src, dst, "move")

    def add_delete(self, path):
        return self.add(path, path, "delete")

    # ---- validation -----------------------------------------------------
    def validate(self):
        errors = []
        seen_dst = {}
        for p in self.plans:
            if p.action != "delete" and not os.path.exists(p.src):
                errors.append(f"source does not exist: {p.src}")
            if p.action != "delete" and os.path.exists(p.dst) and p.dst != p.src:
                errors.append(f"destination already exists: {p.dst}")
            if p.action != "delete":
                parent = os.path.dirname(p.dst)
                if parent and not os.path.isdir(parent):
                    errors.append(f"destination directory missing: {parent}")
            if p.dst in seen_dst:
                errors.append(f"duplicate destination: {p.dst}")
            seen_dst[p.dst] = True
        if errors:
            raise RenameError("; ".join(errors))
        return True

    def preview(self):
        """Return human-readable plan lines without touching the filesystem."""
        lines = []
        for p in self.plans:
            src = os.path.relpath(p.src, self.root) if p.src.startswith(self.root) else p.src
            dst = os.path.relpath(p.dst, self.root) if p.dst.startswith(self.root) else p.dst
            lines.append(f"{p.action:6} {src} -> {dst}")
        return lines

    def dry_run(self):
        self.validate()
        return self.preview()

    # ---- execution ------------------------------------------------------
    def apply(self, *, rollback_on_error=True):
        self.validate()
        done = []
        try:
            for p in self.plans:
                self._execute(p)
                done.append(p)
                self._log(f"{p.action}: {p.src} -> {p.dst}")
        except Exception as e:
            if rollback_on_error:
                self._log(f"error ({e}); rolling back {len(done)} operations")
                for p in reversed(done):
                    try:
                        self._undo(p)
                    except Exception as ue:
                        self._log(f"  rollback failed for {p.dst}: {ue}")
            raise RenameError(f"batch failed: {e}") from e
        return len(done)

    def _execute(self, p):
        if p.action == "delete":
            os.remove(p.src)
        elif p.action == "copy":
            os.makedirs(os.path.dirname(p.dst) or ".", exist_ok=True)
            shutil.copy2(p.src, p.dst)
        else:  # rename / move
            os.makedirs(os.path.dirname(p.dst) or ".", exist_ok=True)
            os.rename(p.src, p.dst)

    def _undo(self, p):
        if p.action == "delete":
            # cannot restore a deleted file without a backup — raise so caller sees it
            raise RenameError("cannot undo delete without backup")
        if p.action == "copy":
            if os.path.exists(p.dst):
                os.remove(p.dst)
        else:
            os.rename(p.dst, p.src)
