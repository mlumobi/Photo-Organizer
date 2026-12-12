"""Organize files into YYYY-MM-DD folders using their capture date."""

import argparse
from dataclasses import dataclass, field
from datetime import datetime
import errno
from itertools import count
import os
from pathlib import Path
import re
import shutil
import sys
from tempfile import NamedTemporaryFile
from threading import Event
from typing import Callable

from PIL import Image


HEIF_EXTENSIONS = {".heic", ".heif", ".hif", ".avif"}
TIFF_HEADER = re.compile(rb"MM\x00\x2a|II\x2a\x00")
STAGING_PREFIX = ".photo-organizer-"
METADATA_ERRORS = (OSError, ValueError, SyntaxError, TypeError, IndexError, Image.DecompressionBombError)

ProgressCallback = Callable[[int, int, Path | None], None]


@dataclass
class Summary:
    transferred: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)
    cancelled: bool = False

    def describe(self, copy: bool) -> str:
        status = "Cancelled" if self.cancelled else "Finished"
        action = "copied" if copy else "moved"
        return (
            f"{status}. {self.transferred} {action}, "
            f"{self.skipped} skipped, {len(self.errors)} errors."
        )


def exif_capture_date(exif):
    fields = exif.get_ifd(34665)
    for tag in (36867, 36868):  # DateTimeOriginal and DateTimeDigitized
        value = fields.get(tag) or exif.get(tag)
        if isinstance(value, str):
            try:
                return datetime.strptime(value.strip("\x00 "), "%Y:%m:%d %H:%M:%S").date()
            except ValueError:
                continue
    return None


def capture_date(path: Path):
    if path.suffix.lower() in HEIF_EXTENSIONS:
        # Read embedded EXIF in phone images without decoding the pixel data.
        with path.open("rb") as photo:
            header = photo.read(256 * 1024)
        for marker in TIFF_HEADER.finditer(header):
            try:
                exif = Image.Exif()
                exif.load(header[marker.start():])
                date = exif_capture_date(exif)
                if date is not None:
                    return date
            except METADATA_ERRORS:
                continue
        return None
    with Image.open(path) as photo:
        return exif_capture_date(photo.getexif())


def get_date_created(file_path):
    """Return the capture date, or the file's local modification date."""
    path = Path(file_path)
    try:
        date = capture_date(path)
        if date is not None:
            return date
    except METADATA_ERRORS:
        pass
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).date()
    except (OSError, OverflowError, ValueError):
        return None


def same_content(first: Path, second: Path) -> bool:
    if second.is_symlink() or not second.is_file():
        return False
    if first.stat().st_size != second.stat().st_size:
        return False
    with first.open("rb") as a, second.open("rb") as b:
        for block in iter(lambda: a.read(1024 * 1024), b""):
            if block != b.read(len(block)):
                return False
        return not b.read(1)


def file_signature(path: Path) -> tuple[int, int, int, int]:
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def publish(staged: Path, destination: Path) -> None:
    if os.name == "nt":
        # Windows rename fails if the destination exists.
        staged.rename(destination)
        return

    try:
        os.link(staged, destination)
        return
    except OSError as error:
        if error.errno not in (errno.EPERM, errno.ENOTSUP, errno.ENOSYS, errno.EXDEV):
            raise

    # External volumes such as exFAT may lack hard-link support.
    with staged.open("rb") as source:
        with destination.open("xb") as output:
            try:
                shutil.copyfileobj(source, output)
                output.flush()
                shutil.copystat(staged, destination)
            except OSError:
                destination.unlink(missing_ok=True)
                raise


def transfer(source: Path, folder: Path, *, copy: bool) -> bool:
    folder.mkdir(exist_ok=True)
    if folder.is_symlink() or folder.resolve().parent != folder.parent:
        raise OSError(f"The date folder must be inside the destination: {folder}")

    staged = None
    original = file_signature(source)
    try:
        for number in count(1):
            name = source.name if number == 1 else f"{source.stem}_{number}{source.suffix}"
            destination = folder / name
            if source == destination:
                return False
            try:
                if destination.exists() or destination.is_symlink():
                    if same_content(source, destination):
                        return False
                    continue
                if staged is None:
                    with NamedTemporaryFile(prefix=STAGING_PREFIX, suffix=".tmp", dir=folder, delete=False) as file:
                        staged = Path(file.name)
                    shutil.copy2(source, staged)
                    if file_signature(source) != original or not same_content(source, staged):
                        raise OSError("The source changed while it was being copied")
                publish(staged, destination)
            except FileExistsError:
                if same_content(source, destination):
                    return False
                continue
            if not copy:
                if file_signature(source) != original:
                    raise OSError("The file was copied but the source changed and was kept")
                source.unlink()
            return True
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def organize_photos(
    source_folder, destination_folder, *, copy: bool = False,
    progress: ProgressCallback | None = None, cancel: Event | None = None,
) -> Summary:
    """Organize a snapshot of the source tree and report each file's progress."""
    source = Path(source_folder).expanduser().resolve()
    destination = Path(destination_folder).expanduser().resolve()
    if not source.is_dir():
        raise ValueError(f"Source folder does not exist: {source}")
    if destination.exists() and not destination.is_dir():
        raise ValueError(f"Destination is not a folder: {destination}")

    summary = Summary()
    files = []
    for root, directories, names in os.walk(source, onerror=lambda error: summary.errors.append(str(error))):
        if cancel is not None and cancel.is_set():
            summary.cancelled = True
            return summary
        root = Path(root)
        directories[:] = sorted(
            name for name in directories if root / name != destination and not (root / name).is_symlink()
        )
        files.extend(
            root / name for name in sorted(names)
            if not name.startswith(("._", STAGING_PREFIX))
            and not (root / name).is_symlink() and (root / name).is_file()
        )

    if progress is not None:
        progress(0, len(files), None)
    for index, path in enumerate(files, 1):
        if cancel is not None and cancel.is_set():
            summary.cancelled = True
            break
        try:
            date = get_date_created(path)
            if date is None:
                raise OSError("Could not read a date for this file")
            destination.mkdir(parents=True, exist_ok=True)
            if transfer(path, destination / date.isoformat(), copy=copy):
                summary.transferred += 1
            else:
                summary.skipped += 1
        except OSError as error:
            summary.errors.append(f"{path}: {error}")
        if progress is not None:
            progress(index, len(files), path)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", action="store_true", help="Use a terminal instead of the desktop window")
    parser.add_argument("--copy", action="store_true", help="Keep source files when using --cli")
    parser.add_argument("source", nargs="?", help="Source folder for --cli")
    parser.add_argument("destination", nargs="?", help="Destination folder for --cli")
    args = parser.parse_args()

    if not args.cli:
        if args.source or args.destination or args.copy:
            parser.error("Folder arguments and --copy require --cli.")
        try:
            from photo_organizer_ui import launch
        except ImportError as error:
            print(f"Could not load the desktop interface: {error}. Try --cli.", file=sys.stderr)
            return 1
        return launch()

    try:
        source = args.source or input("Source folder: ").strip().strip("'\"")
        destination = args.destination or input("Destination folder: ").strip().strip("'\"")
        if not source or not destination:
            parser.error("Provide both source and destination folders.")
        result = organize_photos(source, destination, copy=args.copy)
    except (OSError, ValueError, EOFError) as error:
        print(error, file=sys.stderr)
        return 1
    print(result.describe(args.copy))
    for error in result.errors:
        print(error, file=sys.stderr)
    return int(bool(result.errors))


if __name__ == "__main__":
    raise SystemExit(main())
