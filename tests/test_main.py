from __future__ import annotations

import os
from importlib.metadata import version
from io import StringIO
from typing import TYPE_CHECKING

import pytest
from defusedxml.common import EntitiesForbidden

from xml_fmt.__main__ import run

if TYPE_CHECKING:
    from pathlib import Path

    from pytest_mock import MockerFixture


@pytest.fixture
def min_xml_str() -> str:
    return "<?xml version='1.0' encoding='utf-8'?>\n<root />"


@pytest.fixture
def min_xml(tmp_path: Path, min_xml_str: str) -> Path:
    path = tmp_path / "name.xml"
    path.write_text(min_xml_str)
    return path


def test_xml_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        run(["--help"])

    assert exc.value.code == 0

    out, err = capsys.readouterr()
    assert not err
    assert "XML (XSD)" in out


@pytest.mark.parametrize("flag", [pytest.param("-V", id="short"), pytest.param("--version", id="long")])
def test_xml_version(capsys: pytest.CaptureFixture[str], flag: str) -> None:
    with pytest.raises(SystemExit) as exc:
        run([flag])

    assert (exc.value.code, *capsys.readouterr()) == (0, f"xml-fmt ({version('xml-fmt')})\n", "")


def test_xml_format_no_print_diff(capsys: pytest.CaptureFixture[str], tmp_path: Path, min_xml_str: str) -> None:
    xml = tmp_path / "name.xml"
    xml.write_text("<?xml version='1.0' encoding='utf-8'?>\n<root></root>\n")

    exit_code = run([str(xml), "--no-print-diff"])

    assert xml.read_text() == min_xml_str
    assert exit_code == 1

    out, err = capsys.readouterr()
    assert not err
    assert out.splitlines() == []


def test_xml_format_already_good(
    capsys: pytest.CaptureFixture[str], min_xml: Path, monkeypatch: pytest.MonkeyPatch, min_xml_str: str
) -> None:
    monkeypatch.setenv("NO_FMT", "1")

    exit_code = run([str(min_xml)])
    assert exit_code == 0

    assert min_xml.read_text(encoding="utf-8") == min_xml_str

    out, err = capsys.readouterr()
    assert not err
    assert out.splitlines() == [f"no change for {min_xml}"]


def test_xml_stdin(capsys: pytest.CaptureFixture[str], mocker: MockerFixture, min_xml_str: str) -> None:
    mocker.patch("sys.stdin", StringIO("<?xml version='1.0' encoding='utf-8'?>\n<root></root>\n"))

    exit_code = run(["-"])
    assert exit_code == 1

    out, err = capsys.readouterr()
    assert not err
    assert out == min_xml_str


@pytest.mark.parametrize(
    "declaration",
    [
        pytest.param('<!ENTITY secret SYSTEM "file:///etc/passwd">', id="external"),
        pytest.param('<!ENTITY secret "expanded">', id="internal"),
    ],
)
def test_xml_rejects_entities(tmp_path: Path, declaration: str) -> None:
    xml = tmp_path / "name.xml"
    raw = f"<!DOCTYPE root [{declaration}]><root>&secret;</root>"
    xml.write_text(raw)

    with pytest.raises(EntitiesForbidden):
        run([str(xml)])

    assert xml.read_text() == raw


def test_xml_path_missing(capsys: pytest.CaptureFixture[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SystemExit):
        run(["demo.xml"])

    out, err = capsys.readouterr()
    assert "\nxml-fmt: error: argument inputs: path does not exist\n" in err
    assert not out


def test_xml_path_is_folder(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    path = tmp_path / "demo.xml"
    os.mkfifo(path)

    with pytest.raises(SystemExit):
        run([str(path)])

    out, err = capsys.readouterr()
    assert "\nxml-fmt: error: argument inputs: path is not a file\n" in err
    assert not out


def test_xml_path_no_read(capsys: pytest.CaptureFixture[str], min_xml: Path) -> None:
    start = min_xml.stat().st_mode
    min_xml.chmod(0o000)

    try:
        with pytest.raises(SystemExit):
            run([str(min_xml)])
    finally:
        min_xml.chmod(start)

    out, err = capsys.readouterr()
    assert "\nxml-fmt: error: argument inputs: cannot read path\n" in err
    assert not out


def test_xml_path_no_write(capsys: pytest.CaptureFixture[str], min_xml: Path) -> None:
    start = min_xml.stat().st_mode
    min_xml.chmod(0o400)

    try:
        with pytest.raises(SystemExit):
            run([str(min_xml)])
    finally:
        min_xml.chmod(start)

    out, err = capsys.readouterr()
    assert "\nxml-fmt: error: argument inputs: cannot write path\n" in err
    assert not out


@pytest.mark.parametrize(
    ("raw", "formatted"),
    [
        pytest.param(
            '<p:root xmlns:p="urn:x"><p:child p:id="1" /></p:root>',
            """<p:root xmlns:p="urn:x">
  <p:child p:id="1" />
</p:root>""",
            id="prefixed-element-and-attribute",
        ),
        pytest.param(
            """<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:tns="urn:mine" targetNamespace="urn:mine">
<xs:element type="tns:Foo" /></xs:schema>""",
            """<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:tns="urn:mine" targetNamespace="urn:mine">
  <xs:element type="tns:Foo" />
</xs:schema>""",
            id="xsd-type-reference",
        ),
        pytest.param(
            '<p:root xmlns:p="urn:outer"><p:child xmlns:p="urn:inner"/><p:sibling/></p:root>',
            """<p:root xmlns:p="urn:outer">
  <p:child xmlns:p="urn:inner" />
  <p:sibling />
</p:root>""",
            id="nested-rebinding",
        ),
        pytest.param(
            '<root xmlns="urn:x"><child xmlns=""><leaf/></child><sibling id="1"/></root>',
            """<root xmlns="urn:x">
  <child xmlns="">
    <leaf />
  </child>
  <sibling id="1" />
</root>""",
            id="default-namespace-reset",
        ),
        pytest.param(
            '<a:root xmlns:a="urn:x" xmlns:b="urn:x"><b:child b:id="1"/></a:root>',
            """<a:root xmlns:a="urn:x" xmlns:b="urn:x">
  <b:child b:id="1" />
</a:root>""",
            id="namespace-aliases",
        ),
        pytest.param(
            '<ns1:root xmlns:ns1="urn:x"><ns1:child xml:lang="en"/></ns1:root>',
            """<ns1:root xmlns:ns1="urn:x">
  <ns1:child xml:lang="en" />
</ns1:root>""",
            id="serializer-reserved-prefixes",
        ),
        pytest.param(
            '<root><child xmlns:p="urn:x" ref="p:Name"/><sibling xmlns:p="urn:y" ref="p:Name"/></root>',
            """<root>
  <child xmlns:p="urn:x" ref="p:Name" />
  <sibling xmlns:p="urn:y" ref="p:Name" />
</root>""",
            id="scoped-declarations-in-values",
        ),
    ],
)
def test_xml_keeps_namespaces(tmp_path: Path, raw: str, formatted: str) -> None:
    xml = tmp_path / "name.xml"
    xml.write_text(raw, encoding="utf-8")

    assert run([str(xml), "--no-print-diff"]) == 1
    assert xml.read_text(encoding="utf-8") == f"<?xml version='1.0' encoding='utf-8'?>\n{formatted}"


def test_xml_keeps_comments_and_processing_instructions(tmp_path: Path) -> None:
    xml = tmp_path / "name.xml"
    xml.write_text("<!-- license -->\n<?app before?>\n<root><!-- inner --><?app inside?><a/></root>\n<!-- end -->\n")

    exit_code = run([str(xml), "--no-print-diff"])

    assert exit_code == 1
    assert xml.read_text() == (
        "<?xml version='1.0' encoding='utf-8'?>\n"
        "<!-- license -->\n"
        "<?app before?>\n"
        "<root>\n"
        "  <!-- inner -->\n"
        "  <?app inside?>\n"
        "  <a />\n"
        "</root>\n"
        "<!-- end -->"
    )


@pytest.mark.parametrize(
    "doctype",
    [
        pytest.param(
            '<!DOCTYPE module PUBLIC "-//Checkstyle//DTD Checkstyle Configuration 1.3//EN"'
            ' "https://checkstyle.org/dtds/configuration_1_3.dtd">',
            id="public",
        ),
        pytest.param('<!DOCTYPE root SYSTEM "root.dtd">', id="system"),
        pytest.param("<!DOCTYPE root SYSTEM 'say \"hi\".dtd'>", id="quoted-system"),
    ],
)
def test_xml_keeps_doctype(tmp_path: Path, doctype: str) -> None:
    name = doctype.split()[1]
    xml = tmp_path / "name.xml"
    xml.write_text(f"<!-- before -->\n{doctype}\n<!-- after -->\n<{name}><a/></{name}>\n")

    exit_code = run([str(xml), "--no-print-diff"])

    assert exit_code == 1
    assert xml.read_text() == (
        "<?xml version='1.0' encoding='utf-8'?>\n"
        f"<!-- before -->\n{doctype}\n<!-- after -->\n"
        f"<{name}>\n  <a />\n</{name}>"
    )


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        pytest.param("<!DOCTYPE root>", "", id="bare"),
        pytest.param("<!DOCTYPE root [<!ELEMENT root EMPTY>]>", "", id="internal"),
        pytest.param(
            '<!DOCTYPE root SYSTEM "root.dtd" [<!ELEMENT root EMPTY>]>',
            '<!DOCTYPE root SYSTEM "root.dtd">\n',
            id="external-and-internal",
        ),
        pytest.param(
            '<!DOCTYPE root PUBLIC "example  grammar" "root.dtd">',
            '<!DOCTYPE root PUBLIC "example grammar" "root.dtd">\n',
            id="public-whitespace",
        ),
    ],
)
def test_xml_formats_doctype(tmp_path: Path, source: str, expected: str) -> None:
    xml = tmp_path / "name.xml"
    xml.write_text(f"{source}\n<root/>")

    assert run([str(xml), "--no-print-diff"]) == 1
    assert xml.read_text() == f"<?xml version='1.0' encoding='utf-8'?>\n{expected}<root />"
    assert run([str(xml), "--check"]) == 0
