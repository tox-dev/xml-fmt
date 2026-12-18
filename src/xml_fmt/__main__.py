"""Format XMLs."""

from __future__ import annotations

__lazy_modules__ = [
    "defusedxml.ElementTree",
    "difflib",
    "pathlib",
    "xml.etree.ElementTree",
]

import os
import sys
from argparse import Action, ArgumentDefaultsHelpFormatter, ArgumentParser, ArgumentTypeError, Namespace
from difflib import unified_diff
from pathlib import Path
from xml.etree.ElementTree import (  # ruff:ignore[suspicious-xml-etree-import] only formats a tree parsed by defusedxml
    Comment,
    Element,
    ProcessingInstruction,
    TreeBuilder,
    indent,
)

from defusedxml.ElementTree import DefusedXMLParser, tostring

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence


class _Options(Namespace):
    inputs: list[Path | None]
    stdout: bool
    check: bool
    no_print_diff: bool

    indent: str
    expand_empty_elements: bool


def run(args: Sequence[str] | None = None) -> int:
    parser = _build_cli()
    opts = _Options()
    parser.parse_args(args=args, namespace=opts)
    results = [_handle_one(filename, opts) for filename in opts.inputs]
    return 1 if any(results) else 0  # exit with non success on change


class _Formatter(ArgumentDefaultsHelpFormatter):
    def __init__(self, prog: str) -> None:
        super().__init__(prog, max_help_position=29, width=240)


class _VersionAction(Action):
    def __call__(  # ty: ignore[missing-override-decorator]  # Python 3.11 has no typing.override
        self,
        parser: ArgumentParser,
        namespace: Namespace,
        values: str | Sequence[str] | None,
        option_string: str | None = None,
    ) -> None:
        del namespace, values, option_string
        from importlib.metadata import version  # ruff:ignore[import-outside-top-level] only needed for --version

        sys.stdout.write(f"{parser.prog} ({version('xml-fmt')})\n")
        parser.exit()


def _build_cli() -> ArgumentParser:
    parser = ArgumentParser(formatter_class=_Formatter, prog="xml-fmt")
    parser.add_argument(
        "-V",
        "--version",
        action=_VersionAction,
        help="version of the project",
        nargs=0,
    )

    mode_group = parser.add_argument_group("run mode")
    mode = mode_group.add_mutually_exclusive_group()
    msg = "print the formatted XML to the stdout, implied if reading from stdin"
    mode.add_argument("-s", "--stdout", action="store_true", help=msg)
    msg = "check and fail if any input would be formatted, printing any diffs"
    mode.add_argument("--check", action="store_true", help=msg)
    mode_group.add_argument(
        "-n",
        "--no-print-diff",
        action="store_true",
        help="controls if to print diff - when running in check mode",
    )

    format_group = parser.add_argument_group("formatting behavior")
    format_group.add_argument("--indent", default="  ", help="indentation characters to use - two space by default")
    format_group.add_argument(
        "--expand-empty-elements",
        action="store_true",
        help="controls if empty XML elements should be collapsed into a self closing element or expanded",
    )

    msg = "XML (XSD) file(s) to format, use '-' to read from stdin"
    parser.add_argument("inputs", nargs="+", type=_path_creator, help=msg)
    return parser


def _path_creator(argument: str) -> Path | None:
    if argument == "-":
        return None  # stdin, no further validation needed
    path = Path(argument).absolute()
    if not path.exists():
        msg = "path does not exist"
        raise ArgumentTypeError(msg)
    if not path.is_file():
        msg = "path is not a file"
        raise ArgumentTypeError(msg)
    if not os.access(path, os.R_OK):
        msg = "cannot read path"
        raise ArgumentTypeError(msg)
    if not os.access(path, os.W_OK):
        msg = "cannot write path"
        raise ArgumentTypeError(msg)
    return path


def _handle_one(filename: Path | None, opts: _Options) -> bool:
    before = str(sys.stdin.read()) if filename is None else filename.read_text(encoding="utf-8")
    formatted = _format(before, opts)

    changed = before != formatted
    if filename is None or opts.stdout:  # when reading from stdin or writing to stdout, print new format
        print(formatted, end="")  # ruff:ignore[print] the formatted XML is the command output
        return changed

    if before != formatted and not opts.check:
        filename.write_text(formatted, encoding="utf-8")
    if opts.no_print_diff:
        return changed
    try:
        name = str(filename.relative_to(Path.cwd()))
    except ValueError:
        name = str(filename)
    if changed:
        diff = unified_diff(before.splitlines(), formatted.splitlines(), fromfile=name, tofile=name)
        print("\n".join(_color_diff(diff)))  # ruff:ignore[print] the diff is the command output
    else:
        print(f"no change for {name}")  # ruff:ignore[print] the status is the command output
    return changed


class _Builder:
    def __init__(self) -> None:
        self._tree = TreeBuilder(insert_comments=True, insert_pis=True)
        self._depth = 0
        self._root_seen = False
        self.before_root: list[str] = []
        self.after_root: list[str] = []
        self._namespaces: dict[str, str] = {}

    def start(self, tag: str, attrs: dict[str, str]) -> None:
        self._depth += 1
        self._root_seen = True
        self._tree.start(
            _qualified_name(tag), self._namespaces | {_qualified_name(key): value for key, value in attrs.items()}
        )
        self._namespaces.clear()

    def end(self, tag: str) -> None:
        self._depth -= 1
        self._tree.end(_qualified_name(tag))

    def start_ns(self, prefix: str, uri: str) -> None:  # simplint: ignore[unused-definition]  # called by XMLParser
        self._namespaces[f"xmlns:{prefix}" if prefix else "xmlns"] = uri

    def data(self, data: str) -> None:
        self._tree.data(data)

    def comment(self, text: str) -> None:
        if self._depth:
            self._tree.comment(text)
        else:
            self._outside(tostring(Comment(text), encoding="unicode"))

    def _outside(self, node: str) -> None:
        (self.after_root if self._root_seen else self.before_root).append(node)

    def pi(self, target: str, text: str | None = None) -> None:
        if self._depth:
            self._tree.pi(target, text)
        else:
            self._outside(tostring(ProcessingInstruction(target, text), encoding="unicode"))

    def doctype(  # simplint: ignore[unused-definition]  # called by XMLParser
        self, name: str, pubid: str | None, system: str | None
    ) -> None:
        if system is None:  # pragma: >=3.15 cover
            return  # Python 3.15 also reports doctypes without an external id, which cannot be told from a lost subset
        declaration = f"SYSTEM {_quote(system)}" if pubid is None else f"PUBLIC {_quote(pubid)} {_quote(system)}"
        self.before_root.append(f"<!DOCTYPE {name} {declaration}>")

    def close(self) -> Element:
        return self._tree.close()


def _quote(value: str) -> str:
    return f"'{value}'" if '"' in value else f'"{value}"'


def _qualified_name(name: str) -> str:
    # ElementTree reports Expat's expanded names as {uri}local or {uri}local}prefix.
    _, _, local_name = name.partition("}")
    if not local_name:
        return name
    local_name, _, prefix = local_name.partition("}")
    return f"{prefix}:{local_name}" if prefix else local_name


def _format(raw: str, opts: _Options) -> str:
    builder = _Builder()
    parser = DefusedXMLParser(target=builder)
    parser.parser.namespace_prefixes = True
    parser.feed(raw)
    element = parser.close()
    indent(element, opts.indent)
    declaration, root = tostring(
        element,
        encoding="unicode",
        xml_declaration=True,
        short_empty_elements=not opts.expand_empty_elements,
    ).split("\n", 1)
    return "\n".join([declaration, *builder.before_root, root, *builder.after_root])


def _color_diff(diff: Iterable[str]) -> Iterable[str]:
    green: str = "\u001b[32m"
    red: str = "\u001b[31m"
    reset: str = "\u001b[0m"
    for line in diff:
        if line.startswith("+"):
            yield f"{green}{line}{reset}"
        elif line.startswith("-"):
            yield f"{red}{line}{reset}"
        else:
            yield line


__all__ = [
    "run",
]


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
