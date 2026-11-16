import io
import stat
import zipfile
import os
from pathlib import Path
from dataclasses import dataclass

from app.services.archives import ArchiveValidationError, _safe_entry_name


def detect_kind(data: bytes, name: str = "") -> str:
    head = data[:16384].lstrip().lower()
    if head.startswith(b"%pdf-"): return "pdf"
    if head.startswith((b"<!doctype html", b"<html", b"<body", b"<head",b'<div',b'<p ',b'<table')) or b"<html" in head: return "html"
    if not data:return 'empty_file'
    if head.startswith(b'{') and (b'"successful":false' in head or b'"success":false' in head):return 'source_download_error'
    if data.startswith(b'\x1f\x8b'):return 'gzip'
    if head.startswith(b'<?xml') and b'word' in head:return 'word_xml'
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                names = set(z.namelist())
            if "word/document.xml" in names: return "docx"
            if "xl/workbook.xml" in names: return "xlsx"
            return "zip"
        except zipfile.BadZipFile: return "invalid_zip"
    if data.startswith((b"\x89PNG", b"\xff\xd8\xff", b"BM", b"II*\x00", b"MM\x00*")): return "image"
    if data.startswith(b"\xd0\xcf\x11\xe0"): return "xls" if name.lower().endswith(".xls") else "doc"
    if data.startswith(b"Rar!"): return "rar"
    if data.startswith(b"7z\xbc\xaf\x27\x1c"): return "7z"
    if name.lower().endswith((".html", ".htm")): return "html"
    if name.lower().endswith('.txt'):return 'text'
    return "unsupported_format"


@dataclass
class Leaf:
    name: str
    data: bytes
    kind: str


def decoded_zip_name(info):
    name=info.filename
    if not(info.flag_bits & 0x800):
        try:raw=name.encode('cp437')
        except UnicodeEncodeError:return name
        for encoding in ('utf-8','gb18030'):
            try:return raw.decode(encoding)
            except UnicodeDecodeError:pass
    return name


def validate_entries(z: zipfile.ZipFile, settings):
    infos = z.infolist()
    if len(infos) > settings.max_archive_files: raise ArchiveValidationError("ARCHIVE_FILE_LIMIT")
    total = 0
    for f in infos:
        _safe_entry_name(f.filename)
        if stat.S_ISLNK(f.external_attr >> 16): raise ArchiveValidationError("ARCHIVE_SYMLINK")
        if f.flag_bits & 1: raise ArchiveValidationError("ARCHIVE_ENCRYPTED")
        if f.file_size > 512 * 1024**2: raise ArchiveValidationError("ARCHIVE_SINGLE_FILE_LIMIT")
        if f.file_size / max(f.compress_size, 1) > 1000: raise ArchiveValidationError("ARCHIVE_RATIO_LIMIT")
        total += f.file_size
        if total > settings.max_archive_bytes: raise ArchiveValidationError("ARCHIVE_BYTES_LIMIT")
    return infos


def walk_archive(data: bytes, settings, prefix="", depth=0, budget=None):
    if budget is None: budget = [0, 0]
    if depth > 3:
        yield Leaf(prefix, b"", "archive_depth_limit"); return
    if detect_kind(data) in {'rar','7z'}:
        yield from walk_libarchive(data,settings,prefix,depth,budget)
        return
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for f in validate_entries(z, settings):
                if f.is_dir(): continue
                budget[0] += 1; budget[1] += f.file_size
                if budget[0] > settings.max_archive_files or budget[1] > settings.max_archive_bytes:
                    yield Leaf(prefix, b"", "archive_budget_limit"); return
                decoded=decoded_zip_name(f);_safe_entry_name(decoded)
                content = z.read(f); name = prefix + decoded
                kind = detect_kind(content, name)
                if kind in {"zip","rar","7z"}:
                    yield from walk_archive(content, settings, name + "/", depth + 1, budget)
                else:
                    yield Leaf(name, content, kind)
    except (zipfile.BadZipFile, ArchiveValidationError, RuntimeError):
        yield Leaf(prefix or "archive", b"", "invalid_archive")


def walk_libarchive(data,settings,prefix,depth,budget):
    """Read RAR/7z in memory; never extract paths or execute external programs."""
    bundled=Path(__file__).resolve().parents[2]/'.tools/libarchive/usr/lib/x86_64-linux-gnu/libarchive.so.13'
    if bundled.exists():os.environ.setdefault('LIBARCHIVE',str(bundled))
    try:
        import libarchive
    except (ImportError,OSError,AttributeError):
        yield Leaf(prefix,b'', 'archive_reader_unavailable');return
    try:
        with libarchive.memory_reader(data) as archive:
            for entry in archive:
                _safe_entry_name(entry.pathname)
                if entry.issym or entry.islnk or not(entry.isfile or entry.isdir):raise ArchiveValidationError('ARCHIVE_LINK_OR_SPECIAL')
                if entry.isdir:continue
                budget[0]+=1
                if budget[0]>settings.max_archive_files:raise ArchiveValidationError('ARCHIVE_FILE_LIMIT')
                if entry.size and entry.size>512*1024**2:raise ArchiveValidationError('ARCHIVE_SINGLE_FILE_LIMIT')
                content=bytearray()
                for block in entry.get_blocks():
                    content.extend(block);budget[1]+=len(block)
                    if len(content)>512*1024**2 or budget[1]>settings.max_archive_bytes:raise ArchiveValidationError('ARCHIVE_BYTES_LIMIT')
                name=prefix+entry.pathname;content=bytes(content);kind=detect_kind(content,name)
                if kind in {'zip','rar','7z'}:yield from walk_archive(content,settings,name+'/',depth+1,budget)
                else:yield Leaf(name,content,kind)
    except Exception:
        yield Leaf(prefix or 'archive',b'', 'invalid_archive')
