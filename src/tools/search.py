"""Code search tools built on grep.

Output format (one match per line)::

    /absolute/path_to_file.py:<line_number> <line_content>
"""

import posixpath
import re
import shlex
from typing import Optional, Tuple

from src.tools.executor import Executor

MAX_MATCHES = 200
_GREP_LINE = re.compile(r"^(.*?):(\d+):(.*)$")
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_WILDCARD = re.compile(r"[*?\[]")


class SearchTools:
    """grep-like searches over the repository behind an executor."""

    def __init__(self, executor: Executor):
        """Bind the tools to an executor (local or Docker)."""
        self.executor = executor

    def search_code(self, pattern: str, file_pattern: str = "*") -> str:
        """Search ``pattern`` (extended regex) in the selected files.

        ``file_pattern`` is a file name glob, a file or directory path, or
        a path ending in a glob such as ``pkg/*.py``.
        """
        file_pattern = file_pattern or "*"
        path, include = self._scope(file_pattern)
        if self.executor.run(f"test -e {shlex.quote(path)}").exit_code != 0:
            return (f"Error: '{file_pattern}' does not exist in the "
                    "repository. Use list_files() to find the right path, or "
                    "a file name glob such as '*.py'.")
        return self._grep(["-E", "-e", pattern], include,
                          f"pattern '{pattern}' in '{file_pattern}'", path)

    def _scope(self, file_pattern: str) -> Tuple[str, str]:
        """Split ``file_pattern`` into the path to search and a name glob."""
        parts = file_pattern.rstrip("/").split("/")
        fixed = next((index for index, part in enumerate(parts)
                      if _WILDCARD.search(part)), len(parts))
        path = self.executor.resolve_path(
            posixpath.join(self.executor.root, "/".join(parts[:fixed])))
        if fixed < len(parts):
            return path, "*" if parts[-1] == "**" else parts[-1]
        if self.executor.run(f"test -d {shlex.quote(path)}").exit_code == 0:
            return path, "*"
        if len(parts) == 1:  # a plain file name matches in any directory
            return self.executor.root, file_pattern
        return path, parts[-1]

    def search_function_or_class_definition_in_code(self, name: str) -> str:
        """Find ``def name`` / ``class name`` definitions in Python files."""
        name = name.split(".")[-1].strip()
        if not _IDENTIFIER.fullmatch(name):
            return f"Error: '{name}' is not a valid Python identifier."
        regex = (rf"^[[:space:]]*(async[[:space:]]+)?(def|class)[[:space:]]+"
                 rf"{name}([^[:alnum:]_]|$)")
        return self._grep(["-E", "-e", regex], "*.py",
                          f"definition of '{name}'")

    def find_references(self, name: Optional[str] = None,
                        filepath: Optional[str] = None,
                        line: Optional[int] = None) -> str:
        """Find every whole-word usage of a symbol in Python files.

        If ``name`` is omitted, the first identifier on ``filepath:line``
        is used as the symbol.
        """
        if not name and filepath and line:
            name = self._identifier_at(filepath, int(line))
        name = (name or "").split(".")[-1].strip()
        if not _IDENTIFIER.fullmatch(name):
            return "Error: give a valid symbol name (or filepath and line)."
        return self._grep(["-w", "-F", "-e", name], "*.py",
                          f"references to '{name}'")

    def _identifier_at(self, filepath: str, line: int) -> str:
        """Return the first non-keyword identifier on a given line."""
        try:
            lines = self.executor.read_text(filepath).splitlines()
            words = _IDENTIFIER.findall(lines[line - 1])
        except (FileNotFoundError, IndexError):
            return ""
        skip = {"def", "class", "async", "return", "self", "import", "from"}
        return next((word for word in words if word not in skip), "")

    def _grep(self, args: list, file_pattern: str, what: str,
              path: Optional[str] = None) -> str:
        """Run grep recursively and format matches as ``path:line content``."""
        command = " ".join(
            ["grep", "-rnHI", "--exclude-dir=.git",
             f"--include={shlex.quote(file_pattern)}",
             *[shlex.quote(arg) for arg in args],
             shlex.quote(path or self.executor.root),
             f"| head -n {MAX_MATCHES + 1}"])
        result = self.executor.run(command)
        if not result.stdout:
            if "grep:" in result.stderr:
                return f"Error: {result.stderr.strip()}"
            return f"No matches for {what}."
        matches = []
        for raw in result.stdout.splitlines()[:MAX_MATCHES]:
            found = _GREP_LINE.match(raw)
            if found:
                path, number, text = found.groups()
                matches.append(f"{path}:{number} {text.strip()}")
        if len(result.stdout.splitlines()) > MAX_MATCHES:
            matches.append(f"... (more than {MAX_MATCHES} matches, refine "
                           "the pattern or file_pattern)")
        return "\n".join(matches)
