"""Glob pattern engine: * ? ** [] {} with a regex compiler.

Syntax
------
*       any chars within one path segment
**      any number of path segments (recursive)
?       exactly one non-separator char
[abc]   character class; [!abc] negation; [a-z] range
{a,b}   brace expansion (alternatives)
\\      escape the next char
"""
import re
from functools import lru_cache


class GlobError(ValueError):
    pass


@lru_cache(maxsize=512)
def compile_glob(pattern, *, case_sensitive=True, dotfiles=False):
    """Compile a glob pattern into a regex ``re.Pattern`` (fullmatch)."""
    i, n = 0, len(pattern)
    out = []

    def emit(literal):
        out.append(re.escape(literal))

    while i < n:
        c = pattern[i]
        if c == "*":
            if i + 1 < n and pattern[i + 1] == "*":
                # consume ** and any trailing slash
                i += 2
                if i < n and pattern[i] == "/":
                    i += 1
                    out.append("(?:.*/)?")       # zero or more whole dirs
                else:
                    out.append(".*")
            else:
                out.append("[^/]*")
                i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        elif c == "[":
            j = i + 1
            neg = False
            if j < n and pattern[j] in "!^":
                neg = True
                j += 1
            cls = ""
            if j < n and pattern[j] == "]":
                cls += "]"
                j += 1
            while j < n and pattern[j] != "]":
                if pattern[j] == "\\" and j + 1 < n:
                    j += 1
                    cls += re.escape(pattern[j])
                elif pattern[j] == "-":
                    cls += "-"
                else:
                    cls += re.escape(pattern[j])
                j += 1
            if j >= n:
                raise GlobError("unterminated character class")
            out.append("[" + ("^" if neg else "") + cls + "]")
            i = j + 1
        elif c == "{":
            j = i + 1
            depth = 1
            while j < n and depth:
                if pattern[j] == "{":
                    depth += 1
                elif pattern[j] == "}":
                    depth -= 1
                j += 1
            if depth:
                raise GlobError("unterminated brace expansion")
            body = pattern[i + 1:j - 1]
            parts = []
            buf, k = "", 0
            while k < len(body):
                if body[k] == "\\" and k + 1 < len(body):
                    buf += body[k + 1]
                    k += 2
                elif body[k] == ",":
                    parts.append(buf)
                    buf = ""
                    k += 1
                else:
                    buf += body[k]
                    k += 1
            parts.append(buf)
            # compile_glob returns a fully anchored pattern (^...$); strip
            # those anchors before embedding as brace alternatives.
            inner = "|".join(
                compile_glob(p, case_sensitive=case_sensitive, dotfiles=dotfiles)
                .pattern[1:-1] for p in parts
            )
            out.append("(?:" + inner + ")")
            i = j
        elif c == "\\":
            if i + 1 >= n:
                raise GlobError("trailing backslash")
            emit(pattern[i + 1])
            i += 2
        else:
            emit(c)
            i += 1

    body = "".join(out)
    if not dotfiles:
        # a leading dot must be matched literally, not by * or ?
        body = re.sub(r"^\[\^/\]\*", r"(?:[^/.][^/]*)?", body)
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile("^" + body + "$", flags)


def fnmatch(path, pattern, *, case_sensitive=True, dotfiles=False):
    """Return True if *path* matches *pattern* (whole path, / = separator)."""
    return bool(compile_glob(pattern, case_sensitive=case_sensitive,
                             dotfiles=dotfiles).match(path))


def glob_paths(root, pattern, *, recursive_walk=True, case_sensitive=True):
    """Return sorted file paths under *root* matching *pattern* (relative paths)."""
    import os
    rx = compile_glob(pattern, case_sensitive=case_sensitive)
    found = []
    root = os.path.abspath(root)
    for base, dirs, files in os.walk(root):
        relbase = os.path.relpath(base, root).replace("\\", "/")
        if relbase == ".":
            relbase = ""
        for name in files:
            rel = f"{relbase}/{name}" if relbase else name
            if rx.match(rel):
                found.append(rel)
        if not recursive_walk:
            dirs[:] = []
    return sorted(found)
