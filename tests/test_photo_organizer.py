import os
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import tkinter as tk
import unittest
from unittest.mock import patch

from PIL import Image

from photo_organizer import get_date_created, organize_photos
from photo_organizer_ui import PhotoOrganizerWindow


def write_photo(path: Path, color="red"):
    exif = Image.Exif()
    exif[36867] = "2026:02:14 22:30:00"
    with Image.new("RGB", (8, 8), color) as image:
        image.save(path, exif=exif)


class OrganizerTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.source = Path(temporary.name) / "待整理"
        self.album = Path(temporary.name) / "我的相册"
        self.source.mkdir()

    def test_captures_exif_and_falls_back_to_local_modified_date(self):
        photo = self.source / "photo.jpg"
        write_photo(photo)
        plain = self.source / "no_metadata.png"
        with Image.new("RGB", (8, 8)) as image:
            image.save(plain)
        changed = datetime(2026, 3, 4, 12).timestamp()
        os.utime(plain, (changed, changed))
        self.assertEqual(get_date_created(photo).isoformat(), "2026-02-14")
        self.assertEqual(get_date_created(plain).isoformat(), "2026-03-04")

    def test_copy_preserves_source_and_keeps_both_names(self):
        photo = self.source / "photo.jpg"
        write_photo(photo)
        date_folder = self.album / "2026-02-14"
        date_folder.mkdir(parents=True)
        existing = date_folder / photo.name
        write_photo(existing, "blue")
        old = existing.read_bytes()

        first = organize_photos(self.source, self.album, copy=True)
        second = organize_photos(self.source, self.album, copy=True)
        self.assertFalse(first.errors or second.errors)
        self.assertEqual(first.transferred, 1)
        self.assertEqual(second.skipped, 1)
        self.assertEqual(existing.read_bytes(), old)
        self.assertEqual((date_folder / "photo_2.jpg").read_bytes(), photo.read_bytes())
        self.assertEqual(len(list(date_folder.iterdir())), 2)

    def test_in_place_move_is_repeatable(self):
        photo = self.source / "photo.jpg"
        write_photo(photo)
        sidecar = self.source / "._photo.jpg"
        sidecar.write_bytes(b"AppleDouble")
        first = organize_photos(self.source, self.source)
        second = organize_photos(self.source, self.source)
        self.assertFalse(first.errors or second.errors)
        self.assertEqual(first.transferred, 1)
        self.assertEqual(second.skipped, 1)
        self.assertFalse(photo.exists())
        self.assertTrue(sidecar.is_file())
        self.assertTrue((self.source / "2026-02-14" / photo.name).is_file())

    def test_destination_subtree_is_excluded(self):
        nested_album = self.source / "organized"
        nested_album.mkdir()
        old = nested_album / "old.jpg"
        write_photo(old)
        photo = self.source / "new.jpg"
        write_photo(photo)
        result = organize_photos(self.source, nested_album)
        self.assertFalse(result.errors)
        self.assertEqual(result.transferred, 1)
        self.assertTrue(old.is_file())
        self.assertFalse((nested_album / "2026-02-14" / old.name).exists())

    def test_failed_copy_preserves_source_and_leaves_no_partial_file(self):
        photo = self.source / "photo.jpg"
        write_photo(photo)

        def interrupted_copy(_, staging_path):
            staging_path.write_bytes(b"incomplete")
            raise OSError("simulated disk error")

        with patch("photo_organizer.shutil.copy2", side_effect=interrupted_copy):
            result = organize_photos(self.source, self.album)
        self.assertEqual(len(result.errors), 1)
        self.assertTrue(photo.is_file())
        self.assertEqual(list((self.album / "2026-02-14").iterdir()), [])


class DesktopTests(unittest.TestCase):
    def test_desktop_copies_and_shows_completion(self):
        with TemporaryDirectory() as temporary:
            source = Path(temporary) / "source folder"
            target = Path(temporary) / "destination folder"
            source.mkdir()
            photo = source / "photo.jpg"
            write_photo(photo)

            root = tk.Tk()
            try:
                root.withdraw()
                window = PhotoOrganizerWindow(root)
                window.source.set(str(source))
                window.destination.set(str(target))
                window.start_button.invoke()
                deadline = time.monotonic() + 10
                while window.running and time.monotonic() < deadline:
                    root.update()
                    time.sleep(0.02)
                self.assertFalse(window.running)
                self.assertIn("1 copied, 0 skipped, 0 errors", window.status.get())
                self.assertEqual((target / "2026-02-14" / photo.name).read_bytes(), photo.read_bytes())
            finally:
                root.destroy()


if __name__ == "__main__":
    unittest.main()
