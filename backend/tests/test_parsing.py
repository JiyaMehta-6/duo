"""Data Studio parsing: CSV dialects and real OOXML workbooks.

These are pure unit tests - no database, no HTTP - because the parser is the
foundation every import stands on.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services.parsing import ParseError, detect_source_type, open_table
from tests.xlsx_builder import build_xlsx


def write(tmp_path: Path, name: str, content: str | bytes) -> Path:
    """Write bytes exactly as given (no platform newline translation)."""
    path = tmp_path / name
    path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
    return path


def rows_of(path: Path, source_type: str, sheet: str | int | None = None) -> list[list]:
    reader = open_table(path, source_type, sheet)
    return list(reader.iter_rows())


# --------------------------------------------------------------------- CSV


def test_comma_delimiter_and_columns(tmp_path: Path) -> None:
    path = write(tmp_path, "a.csv", "id,name\n1,Widget\n2,Gadget\n")
    reader = open_table(path, "csv")
    assert reader.columns == ["id", "name"]
    assert reader.meta["delimiter"] == ","
    assert rows_of(path, "csv") == [["1", "Widget"], ["2", "Gadget"]]


def test_semicolon_delimiter_is_sniffed(tmp_path: Path) -> None:
    path = write(tmp_path, "b.csv", "id;name;city\n1;Widget;Berlin\n2;Gadget;Paris\n")
    reader = open_table(path, "csv")
    assert reader.meta["delimiter"] == ";"
    assert reader.columns == ["id", "name", "city"]
    assert rows_of(path, "csv")[0] == ["1", "Widget", "Berlin"]


def test_tab_delimiter_is_sniffed(tmp_path: Path) -> None:
    path = write(tmp_path, "c.tsv", "id\tname\n1\tWidget\n")
    assert open_table(path, "csv").meta["delimiter"] == "\t"


def test_utf8_bom_is_stripped_from_the_first_header(tmp_path: Path) -> None:
    path = write(tmp_path, "d.csv", b"\xef\xbb\xbfid,name\n1,Widget\n")
    reader = open_table(path, "csv")
    assert reader.columns == ["id", "name"]
    assert reader.meta["encoding"] == "utf-8-sig"


def test_quoted_fields_keep_delimiters_and_newlines(tmp_path: Path) -> None:
    content = 'id,note\n1,"a, b"\n2,"line one\nline two"\n'
    path = write(tmp_path, "e.csv", content)
    assert rows_of(path, "csv") == [["1", "a, b"], ["2", "line one\nline two"]]


def test_blank_leading_lines_are_skipped(tmp_path: Path) -> None:
    path = write(tmp_path, "f.csv", "\n\nid,name\n1,Widget\n")
    reader = open_table(path, "csv")
    assert reader.columns == ["id", "name"]
    assert rows_of(path, "csv") == [["1", "Widget"]]


def test_short_rows_are_padded_and_counted(tmp_path: Path) -> None:
    path = write(tmp_path, "g.csv", "a,b,c\n1,2\n3,4,5\n")
    assert rows_of(path, "csv") == [["1", "2", None], ["3", "4", "5"]]
    reader = open_table(path, "csv")
    list(reader.iter_rows())
    assert reader.meta["ragged_rows"] == 1


def test_long_rows_are_truncated_and_counted(tmp_path: Path) -> None:
    path = write(tmp_path, "h.csv", "a,b\n1,2,3\n4,5\n")
    reader = open_table(path, "csv")
    assert list(reader.iter_rows()) == [["1", "2"], ["4", "5"]]
    assert reader.meta["ragged_rows"] == 1


def test_blank_cells_become_null_and_values_are_trimmed(tmp_path: Path) -> None:
    path = write(tmp_path, "i.csv", "a,b,c\n  x  ,,3\n")
    assert rows_of(path, "csv") == [["x", None, "3"]]


def test_duplicate_and_blank_headers_become_unique(tmp_path: Path) -> None:
    path = write(tmp_path, "j.csv", "Email,email,,name\n1,2,3,4\n")
    assert open_table(path, "csv").columns == ["Email", "email_2", "column_3", "name"]


def test_empty_file_is_rejected(tmp_path: Path) -> None:
    path = write(tmp_path, "k.csv", "   \n")
    with pytest.raises(ParseError, match="empty"):
        open_table(path, "csv")


def test_header_only_file_has_no_data_rows(tmp_path: Path) -> None:
    path = write(tmp_path, "l.csv", "a,b,c\n")
    reader = open_table(path, "csv")
    assert reader.columns == ["a", "b", "c"]
    assert list(reader.iter_rows()) == []


def test_windows1252_fallback(tmp_path: Path) -> None:
    path = write(tmp_path, "m.csv", b"name,city\nCaf\xe9,And\xe9\n")
    reader = open_table(path, "csv")
    assert reader.meta["encoding"] == "cp1252"
    assert rows_of(path, "csv") == [["Café", "Andé"]]


def test_single_column_file_still_parses(tmp_path: Path) -> None:
    path = write(tmp_path, "n.csv", "value\n1\n2\n")
    reader = open_table(path, "csv")
    assert reader.columns == ["value"]
    assert rows_of(path, "csv") == [["1"], ["2"]]


# ---------------------------------------------------------- file type gate


def test_detect_source_type_by_extension() -> None:
    assert detect_source_type("orders.CSV") == "csv"
    assert detect_source_type("data.tsv") == "csv"
    assert detect_source_type("book.xlsx") == "excel"


def test_unsupported_extension_lists_what_is_supported() -> None:
    with pytest.raises(ParseError, match="Unsupported file type"):
        detect_source_type("report.pdf")


def test_legacy_xls_explains_how_to_convert(tmp_path: Path) -> None:
    with pytest.raises(ParseError, match="save as \\.xlsx"):
        detect_source_type("legacy.xls")


# ------------------------------------------------------------------- XLSX


def xlsx(tmp_path: Path, name: str = "book.xlsx", **kwargs: object) -> Path:
    return build_xlsx(
        tmp_path / name,
        [
            (
                "Data",
                [
                    ["id", "name", "qty", "price", "active", "joined"],
                    [1, "Widget", 3, 9.99, True, ("date", "2024-01-15")],
                    [2, "Gadget", None, None, False, ("date", "2023-11-30")],
                ],
            )
        ],
        **kwargs,  # type: ignore[arg-type]
    )


def test_xlsx_reads_every_cell_type(tmp_path: Path) -> None:
    path = xlsx(tmp_path)
    reader = open_table(path, "excel")
    assert reader.columns == ["id", "name", "qty", "price", "active", "joined"]
    assert rows_of(path, "excel") == [
        ["1", "Widget", "3", "9.99", "TRUE", "2024-01-15"],
        ["2", "Gadget", None, None, "FALSE", "2023-11-30"],
    ]


def test_xlsx_inline_strings_are_read(tmp_path: Path) -> None:
    path = xlsx(tmp_path, "inline.xlsx", inline_strings=True)
    assert rows_of(path, "excel")[0] == [
        "1",
        "Widget",
        "3",
        "9.99",
        "TRUE",
        "2024-01-15",
    ]


def test_xlsx_meta_lists_sheets(tmp_path: Path) -> None:
    path = build_xlsx(
        tmp_path / "multi.xlsx",
        [
            ("Summary", [["a"], [1]]),
            ("Detail", [["b", "c"], [2, 3]]),
        ],
    )
    reader = open_table(path, "excel")
    assert reader.meta["sheet"] == "Summary"
    assert reader.meta["sheets"] == ["Summary", "Detail"]


def test_xlsx_sheet_selection_by_name_and_index(tmp_path: Path) -> None:
    path = build_xlsx(
        tmp_path / "multi.xlsx",
        [
            ("Summary", [["a"], [1]]),
            ("Detail", [["b", "c"], [2, 3]]),
        ],
    )
    assert rows_of(path, "excel", "Detail") == [["2", "3"]]
    assert rows_of(path, "excel", "2") == [["2", "3"]]


def test_xlsx_unknown_sheet_lists_available_ones(tmp_path: Path) -> None:
    path = build_xlsx(tmp_path / "s.xlsx", [("Only", [["a"], [1]])])
    with pytest.raises(ParseError, match="Available sheets: Only"):
        open_table(path, "excel", "Nope")


def test_xlsx_blank_leading_row_is_not_taken_as_the_header(tmp_path: Path) -> None:
    path = build_xlsx(tmp_path / "blank.xlsx", [("S", [[None, None], ["a", "b"], [1, 2]])])
    reader = open_table(path, "excel")
    assert reader.columns == ["a", "b"]
    assert rows_of(path, "excel") == [["1", "2"]]


def test_xlsx_short_rows_are_padded(tmp_path: Path) -> None:
    path = build_xlsx(
        tmp_path / "ragged.xlsx", [("S", [["a", "b", "c"], [1, 2], [3, 4, 5]])]
    )
    assert rows_of(path, "excel") == [["1", "2", None], ["3", "4", "5"]]


def test_xlsx_empty_sheet_is_rejected(tmp_path: Path) -> None:
    path = build_xlsx(tmp_path / "empty.xlsx", [("S", [])])
    with pytest.raises(ParseError, match="empty"):
        open_table(path, "excel")


def test_xlsx_that_is_not_a_zip_is_rejected(tmp_path: Path) -> None:
    path = write(tmp_path, "fake.xlsx", "this is not a workbook")
    with pytest.raises(ParseError, match="not a valid \\.xlsx"):
        open_table(path, "excel")


def test_xlsx_blank_header_cell_becomes_column_n(tmp_path: Path) -> None:
    path = build_xlsx(tmp_path / "h.xlsx", [("S", [["a", None, "c"], [1, 2, 3]])])
    assert open_table(path, "excel").columns == ["a", "column_2", "c"]
