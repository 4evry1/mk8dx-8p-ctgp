"""Read local PFS0 and CTGP RomFS archives without materializing unused files."""

from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
import os
import stat
import struct
import zipfile

from .assets import LAKITU_MODEL, LAKITU_SHA256, LAKITU_SIZE, select_assets, STREAM_PREFIX
from .course_byaml import STEERING_FILES, repair_course
from .layout import asset_path
from .navigation_assets import install_arrow


CHUNK_SIZE = 1024 * 1024
STEERING_FILE_LIMIT = 1024 * 1024
ENTRY_LIMIT = 16384
METADATA_LIMIT = 4 * CHUNK_SIZE
NO_ENTRY = 0xFFFFFFFF


@dataclass(frozen=True)
class Region:
    offset: int
    size: int

    def slice(self, offset, size):
        if offset < 0 or size < 0 or offset + size > self.size:
            raise ValueError('Entry is outside the archive bounds')
        return Region(self.offset + offset, size)


def read_at(stream, region):
    stream.seek(region.offset)
    data = stream.read(region.size)
    if len(data) != region.size:
        raise ValueError('Truncated archive')
    return data


class Pfs:
    def __init__(self, stream):
        region = Region(0, os.fstat(stream.fileno()).st_size)
        magic, count, string_size, _ = struct.unpack('<4sIII', read_at(stream, region.slice(0, 16)))
        if magic != b'PFS0' or not 1 <= count <= ENTRY_LIMIT or string_size > METADATA_LIMIT:
            raise ValueError('Expected an uncompressed PFS0 NSP or MSP archive')
        table_size = count * 24
        table = read_at(stream, region.slice(16, table_size))
        names = read_at(stream, region.slice(16 + table_size, string_size))
        data_start = 16 + table_size + string_size
        data = region.slice(data_start, region.size - data_start)
        self.files = {}
        for offset, size, name_pos, _ in struct.iter_unpack('<QQII', table):
            end = names.find(b'\0', name_pos)
            if end < 0:
                raise ValueError('Invalid PFS0 name offset')
            name = names[name_pos:end].decode('utf-8')
            if len(asset_path(name).parts) != 1 or name in self.files:
                raise ValueError(f'Invalid PFS0 file {name!r}')
            self.files[name] = data.slice(offset, size)


class MspRomFs:
    def __init__(self, stream):
        archive = Pfs(stream)
        image = archive.files.get('romfs.bin')
        if image is None:
            raise ValueError('CTGP MSP is missing romfs.bin')
        header = struct.unpack('<10Q', read_at(stream, image.slice(0, 80)))
        header_size, _, _, dir_pos, dir_size, _, _, file_pos, file_size, data_pos = header
        if header_size != 80 or not 80 <= data_pos <= min(dir_pos, file_pos):
            raise ValueError('Invalid CTGP RomFS header')
        if max(dir_size, file_size) > METADATA_LIMIT:
            raise ValueError('CTGP RomFS metadata is too large')
        directories = read_at(stream, image.slice(dir_pos, dir_size))
        files = read_at(stream, image.slice(file_pos, file_size))
        data = image.slice(data_pos, min(dir_pos, file_pos) - data_pos)
        self.files = self._entries(directories, files, data)
        self.stream = stream

    @staticmethod
    def _entries(directories, files, data):
        def unpack(table, offset, fmt):
            if offset % 4 or offset + struct.calcsize(fmt) > len(table):
                raise ValueError('Invalid CTGP RomFS table offset')
            return struct.unpack_from(fmt, table, offset)

        def component(table, offset, length):
            if not 1 <= length <= 255 or offset + length > len(table):
                raise ValueError('Invalid CTGP RomFS name length')
            name = asset_path(table[offset:offset + length].decode('utf-8'))
            if len(name.parts) != 1:
                raise ValueError('RomFS entry must be a single path component')
            return name

        stack = [(0, PurePosixPath(), 0)]
        seen_dirs, seen_files, entries = set(), set(), {}
        while stack:
            offset, prefix, parent = stack.pop()
            if offset in seen_dirs or len(seen_dirs) + len(seen_files) >= ENTRY_LIMIT:
                raise ValueError('Cyclic or oversized CTGP RomFS')
            seen_dirs.add(offset)
            actual_parent, sibling, child, file, _, size = unpack(directories, offset, '<6I')
            if actual_parent != parent or (offset == 0 and size != 0):
                raise ValueError('Invalid CTGP RomFS directory link')
            path = prefix / component(directories, offset + 24, size) if offset else prefix
            if sibling != NO_ENTRY:
                stack.append((sibling, prefix, parent))
            if child != NO_ENTRY:
                stack.append((child, path, offset))
            while file != NO_ENTRY:
                if file in seen_files or len(seen_dirs) + len(seen_files) >= ENTRY_LIMIT:
                    raise ValueError('Cyclic or oversized CTGP RomFS')
                seen_files.add(file)
                file_parent, next_file, start, length, _, name_size = unpack(files, file, '<IIQQII')
                name = (path / component(files, file + 32, name_size)).as_posix()
                if file_parent != offset or name in entries:
                    raise ValueError('Invalid CTGP RomFS file link')
                entries[name] = data.slice(start, length)
                file = next_file
        return entries

    def copy(self, name, output):
        region = self.files[name]
        self.stream.seek(region.offset)
        copy_bytes(self.stream, output, region.size)

    def size(self, name):
        return self.files[name].size


class ZipRomFs:
    def __init__(self, archive):
        marker = 'Course/CT_00/course_model.szs'
        entries = archive.infolist()
        if len(entries) > ENTRY_LIMIT:
            raise ValueError('CTGP ZIP contains too many entries')
        roots = {
            info.filename.removesuffix(marker) for info in entries
            if info.filename.endswith(marker) and (
                info.filename == marker or info.filename.endswith('/' + marker)
            )
        }
        if len(roots) != 1:
            raise ValueError('Expected exactly one CTGP RomFS in the ZIP')
        root, = roots
        self.files = {}
        self.archive = archive
        for info in entries:
            if info.is_dir() or not info.filename.startswith(root):
                continue
            asset_path(info.filename)
            name = info.filename.removeprefix(root)
            if name in self.files or stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError(f'Duplicate or linked ZIP asset {name}')
            self.files[name] = info

    def copy(self, name, output):
        with self.archive.open(self.files[name]) as source:
            copy_bytes(source, output, self.size(name))

    def size(self, name):
        return self.files[name].file_size


def copy_bytes(source, output, size):
    while size:
        chunk = source.read(min(size, CHUNK_SIZE))
        if not chunk:
            raise ValueError('Truncated archive payload')
        output.write(chunk)
        size -= len(chunk)


@contextmanager
def ctgp_archive(path):
    with path.open('rb') as stream:
        if stream.read(4) == b'PFS0':
            yield MspRomFs(stream)
        else:
            with zipfile.ZipFile(stream) as archive:
                yield ZipRomFs(archive)


def hash_region(source, region):
    source.seek(region.offset)
    digest = sha256()
    remaining = region.size
    while remaining:
        data = source.read(min(remaining, CHUNK_SIZE))
        if not data:
            raise ValueError('Truncated archive payload')
        digest.update(data)
        remaining -= len(data)
    return digest.hexdigest()


def read_lakitu_model(archive):
    if archive.size(LAKITU_MODEL) != LAKITU_SIZE:
        raise ValueError('Unexpected CTGP Lakitu model size')
    model = BytesIO()
    archive.copy(LAKITU_MODEL, model)
    if sha256(model.getbuffer()).hexdigest() != LAKITU_SHA256:
        raise ValueError('Expected the original CTGP Deluxe 1.1.1 Lakitu model')
    return model.getvalue()


def extract_assets(archive, romfs):
    mapping = select_assets(archive.files)
    sizes = [archive.size(source) for source in mapping.values()]
    if max(sizes) > 512 * 1024**2 or sum(sizes) > 6 * 1024**3:
        raise ValueError('CTGP payload is larger than expected')
    model = read_lakitu_model(archive)
    for target, source in mapping.items():
        path = romfs / target
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as output:
            if target == LAKITU_MODEL:
                output.write(model)
            elif target in STEERING_FILES:
                if archive.size(source) > STEERING_FILE_LIMIT:
                    raise ValueError(f'Oversized CTGP course data {target}')
                course = BytesIO()
                archive.copy(source, course)
                output.write(repair_course(STEERING_FILES[target], course.getvalue()))
            else:
                archive.copy(source, output)
        if target.startswith(STREAM_PREFIX):
            with path.open('rb') as audio:
                if audio.read(4) != b'FSTM':
                    raise ValueError(f'Invalid race stream {target}')
    install_arrow(archive, romfs)
