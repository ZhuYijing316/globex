"""globex — glob matching and transactional batch file operations.

    from globex import fnmatch, glob_paths, Renamer

    fnmatch("src/app.py", "src/*.py")            # True
    glob_paths(".", "**/*.py")                   # recursive search
    Renamer(".").add_pattern("*.txt", "{name}.md").dry_run()
"""
from .glob import compile_glob, fnmatch, glob_paths, GlobError
from .rename import Renamer, RenamePlan, RenameError

__all__ = ["compile_glob", "fnmatch", "glob_paths", "GlobError",
           "Renamer", "RenamePlan", "RenameError"]
__version__ = "0.1.0"
