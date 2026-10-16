import zipfile
from pathlib import Path

import pytest

from app.services.archives import ArchiveValidationError, inspect_outer_archive, validate_archive_pair


def write_zip(path: Path, entries: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)


def test_archive_pair_allows_html_without_attachment(tmp_path: Path) -> None:
    html_path = tmp_path / "html.zip"
    attachment_path = tmp_path / "attachments.zip"
    write_zip(
        html_path,
        {
            "t20260001_100.html": b"<html>one</html>",
            "nested/t20260001_101.html": b"<html>two</html>",
        },
    )
    write_zip(attachment_path, {"t20260001_100.zip": b"PK\x03\x04placeholder"})
    html = inspect_outer_archive(html_path, kind="html")
    attachment = inspect_outer_archive(attachment_path, kind="attachment")
    validate_archive_pair(html, attachment)
    assert html.source_ids == {"t20260001_100", "t20260001_101"}
    assert attachment.source_ids == {"t20260001_100"}


def test_archive_pair_rejects_orphan_attachment(tmp_path: Path) -> None:
    html_path = tmp_path / "html.zip"
    attachment_path = tmp_path / "attachments.zip"
    write_zip(html_path, {"t20260001_100.html": b"<html/>"})
    write_zip(attachment_path, {"t20260001_999.zip": b"PK\x03\x04placeholder"})
    with pytest.raises(ArchiveValidationError, match="无对应 HTML"):
        validate_archive_pair(
            inspect_outer_archive(html_path, kind="html"),
            inspect_outer_archive(attachment_path, kind="attachment"),
        )


def test_archive_rejects_path_traversal(tmp_path: Path) -> None:
    archive_path = tmp_path / "unsafe.zip"
    write_zip(archive_path, {"../t20260001_100.html": b"<html/>"})
    with pytest.raises(ArchiveValidationError, match="不安全路径"):
        inspect_outer_archive(archive_path, kind="html")

