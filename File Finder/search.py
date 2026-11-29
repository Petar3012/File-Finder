"""Read-only file search, using only the Python standard library."""
import os
import stat
import ctypes
from datetime import datetime
from dataclasses import dataclass
from time import monotonic

@dataclass(frozen=True)
class Criteria:
    name: str = ''
    ext: str = ''
    folder: str = ''
    exact: bool = False
    minimum: int | None = None
    maximum: int | None = None
    after: str = ''
    before: str = ''


def roots(folder):
    if folder:
        return [os.path.abspath(folder)]
    if os.name != 'nt':
        return ['/']
    kernel = ctypes.windll.kernel32
    mask = kernel.GetLogicalDrives()
    # Removable, fixed and RAM disks; skip network and optical drives.
    return [f'{chr(65+i)}:\\' for i in range(26)
            if mask & (1 << i) and kernel.GetDriveTypeW(ctypes.c_wchar_p(f'{chr(65+i)}:\\')) in (2, 3, 6)]


def search(criteria, cancel, emit):
    """Send result/progress events to the caller; never touch GUI objects."""
    name = criteria.name.casefold()
    ext = criteria.ext.casefold()
    scanned = matches = skipped = 0
    last = monotonic()
    for root in roots(criteria.folder):
        if cancel.is_set(): break
        emit('status', f'Searching: {root}')
        stack = [root]
        while stack and not cancel.is_set():
            folder = stack.pop()
            try:
                with os.scandir(folder) as entries:
                    for entry in entries:
                        if cancel.is_set(): break
                        try:
                            if entry.is_dir(follow_symlinks=False):
                                if os.name == 'nt':
                                    attr = entry.stat(follow_symlinks=False).st_file_attributes
                                    if attr & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                                        skipped += 1
                                        continue
                                stack.append(entry.path)
                                continue
                            if not entry.is_file(follow_symlinks=False):
                                continue
                            scanned += 1
                            if monotonic() - last >= .25:
                                emit('status', f'Scanned {scanned:,} files | {folder}')
                                last = monotonic()
                            candidate = entry.name.casefold()
                            if ext:
                                stem, suffix = os.path.splitext(candidate)
                                if suffix != '.' + ext: continue
                                candidate = stem
                            if name and (candidate != name if criteria.exact else name not in candidate):
                                continue
                            info = entry.stat(follow_symlinks=False)
                            size = info.st_size
                            if criteria.minimum is not None and size < criteria.minimum: continue
                            if criteria.maximum is not None and size > criteria.maximum: continue
                            modified = datetime.fromtimestamp(info.st_mtime).date().isoformat()
                            if criteria.after and modified < criteria.after: continue
                            if criteria.before and modified > criteria.before: continue
                            emit('result', (entry.name, size, modified, entry.path))
                            matches += 1
                        except (OSError, ValueError, OverflowError):
                            skipped += 1
            except OSError:
                skipped += 1
    return scanned, matches, skipped
