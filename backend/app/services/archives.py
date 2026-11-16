from __future__ import annotations

import hashlib
import re
import zipfile
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from fastapi import UploadFile


SOURCE_UUID_RE = re.compile(r"t\d+_\d+", re.IGNORECASE)
ZIP_MAGIC = b"PK\x03\x04"


class ArchiveValidationError(ValueError):
    pass


@dataclass(frozen=True)
class StoredUpload:
    path: Path
    sha256: str
    size: int


@dataclass(frozen=True)
class ArchiveInspection:
    entry_count: int
    source_ids: frozenset[str]
    expanded_size: int


async def store_upload(upload: UploadFile, destination: Path, *, max_bytes: int = 6 * 1024**3) -> StoredUpload:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp_path = destination.with_suffix(destination.suffix + ".uploading")
    digest = hashlib.sha256()
    size = 0
    try:
        with temp_path.open("wb") as output:
            while chunk := await upload.read(1024 * 1024):
                size += len(chunk)
                if size > max_bytes:
                    raise ArchiveValidationError(f"上传文件超过 {max_bytes} 字节限制")
                digest.update(chunk)
                output.write(chunk)
        if size < len(ZIP_MAGIC):
            raise ArchiveValidationError("上传文件为空或过小")
        with temp_path.open("rb") as source:
            if source.read(len(ZIP_MAGIC)) != ZIP_MAGIC:
                raise ArchiveValidationError("文件扩展名虽为 ZIP，但魔数不正确")
        temp_path.replace(destination)
        return StoredUpload(path=destination, sha256=digest.hexdigest(), size=size)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()


def _safe_entry_name(raw_name: str) -> PurePosixPath:
    normalized = raw_name.replace("\\", "/")
    path = PurePosixPath(normalized)
    if path.is_absolute() or ".." in path.parts:
        raise ArchiveValidationError(f"ZIP 包含不安全路径：{raw_name!r}")
    if path.parts and ":" in path.parts[0]:
        raise ArchiveValidationError(f"ZIP 包含盘符路径：{raw_name!r}")
    return path


def _extract_source_id(filename: str) -> str | None:
    match = SOURCE_UUID_RE.search(filename)
    return match.group(0).lower() if match else None


def inspect_outer_archive(
    path: Path,
    *,
    kind: str,
    max_entries: int = 20_000,
    max_expanded_bytes: int = 15 * 1024**3,
    max_single_entry_bytes: int = 1024**3,
    max_compression_ratio: float = 1_000.0,
) -> ArchiveInspection:
    if kind not in {"html", "attachment"}:
        raise ValueError("kind 必须为 html 或 attachment")
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ArchiveValidationError(f"无法读取 ZIP：{exc}") from exc

    source_ids: set[str] = set()
    expanded_size = 0
    file_count = 0
    with archive:
        infos = archive.infolist()
        if len(infos) > max_entries:
            raise ArchiveValidationError(f"ZIP 条目数 {len(infos)} 超过限制 {max_entries}")
        for info in infos:
            entry_path = _safe_entry_name(info.filename)
            if stat.S_ISLNK(info.external_attr >> 16):
                raise ArchiveValidationError("不接受符号链接 ZIP 条目")
            if info.is_dir():
                continue
            file_count += 1
            if info.flag_bits & 0x1:
                raise ArchiveValidationError(f"不接受加密 ZIP 条目：{info.filename}")
            if info.file_size > max_single_entry_bytes:
                raise ArchiveValidationError(f"单个条目过大：{info.filename}")
            expanded_size += info.file_size
            if expanded_size > max_expanded_bytes:
                raise ArchiveValidationError("ZIP 累计展开大小超过安全限制")
            if info.file_size and info.compress_size == 0:
                raise ArchiveValidationError(f"异常压缩条目：{info.filename}")
            if info.compress_size and info.file_size / info.compress_size > max_compression_ratio:
                raise ArchiveValidationError(f"压缩比异常：{info.filename}")

            suffix = entry_path.suffix.lower()
            expected = ".html" if kind == "html" else ".zip"
            if suffix != expected:
                continue
            source_id = _extract_source_id(entry_path.name)
            if source_id is None:
                raise ArchiveValidationError(f"无法从文件名识别公告 UUID：{info.filename}")
            if source_id in source_ids:
                raise ArchiveValidationError(f"同一 ZIP 内 UUID 重复：{source_id}")
            source_ids.add(source_id)

    if file_count == 0:
        raise ArchiveValidationError("ZIP 中没有文件")
    if not source_ids:
        expected_text = "HTML" if kind == "html" else "公告附件 ZIP"
        raise ArchiveValidationError(f"ZIP 中没有可识别的{expected_text}")
    return ArchiveInspection(
        entry_count=file_count,
        source_ids=frozenset(source_ids),
        expanded_size=expanded_size,
    )


def validate_archive_pair(html: ArchiveInspection, attachment: ArchiveInspection | None) -> None:
    if attachment is None:
        return
    orphan_ids = attachment.source_ids - html.source_ids
    if orphan_ids:
        preview = ", ".join(sorted(orphan_ids)[:5])
        raise ArchiveValidationError(f"附件存在无对应 HTML 的 UUID：{preview}")

