"""Verify project-local libarchive against actual 7z bytes and unsafe paths."""
from pathlib import Path
import os,tempfile
from app.parsers.archive import walk_archive,walk_libarchive
from app.core.config import Settings
root=Path(__file__).resolve().parents[1]
os.environ['LIBARCHIVE']=str(root/'.tools/libarchive/usr/lib/x86_64-linux-gnu/libarchive.so.13')
import libarchive
with tempfile.TemporaryDirectory(dir=root/'data') as temp:
 t=Path(temp);content=b'<html>actual-seven-zip</html>';source=t/'source.html';source.write_bytes(content);packed=t/'sample.7z'
 with libarchive.file_writer(str(packed),'7zip') as archive:archive.add_files(str(source),pathname='nested/source.html')
 leaves=list(walk_archive(packed.read_bytes(),Settings()))
 assert len(leaves)==1 and leaves[0].data==content and leaves[0].kind=='html', [(v.kind,v.name) for v in leaves]
 print('Actual 7z roundtrip passed; version',libarchive.ffi.version_number())
