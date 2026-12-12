# Photo Organizer

Photo Organizer sorts a folder and its subfolders into `YYYY-MM-DD` folders on Windows, macOS, and Linux. It uses the photo's embedded EXIF capture date when available, including EXIF in iPhone HEIC images. Files without a readable capture date use their last modified date.

## Install and open

Run these commands from the repository folder. The desktop app requires Python 3.10 or later with Tkinter.

**Windows**

Double-click **Launch-Photo-Organizer.cmd** in the repository folder. It uses an available Python with Tkinter and installs Pillow into a local `.venv` when needed. First-time installation of Pillow requires network access.

You can also launch from PowerShell.

```powershell
python -m pip install -r requirements.txt
python photo_organizer.py
```

If your Python installation uses the `py` launcher, use `py -3` in place of `python`.

**macOS**

Use a [Python.org installer](https://www.python.org/downloads/macos/) with Tkinter.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python photo_organizer.py
```

**Linux**

Install Tkinter for your Python distribution. On Debian and Ubuntu, run the following commands.

```sh
sudo apt install python3-tk python3-venv
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python photo_organizer.py
```

To check Tkinter, run `python -m tkinter` with the same interpreter used to launch the app. It should open a small window.

## Organize files

1. Select a source folder and a destination.
2. Choose **Copy** to keep the source files or **Move** to remove each source after its copy is written successfully.
3. Click **Organize**. The window shows progress and reports any files it could not organize. **Cancel** stops after the current file.

Same-name files with identical contents are skipped. If their contents differ, both are kept, with names such as `IMG_7215_2.HEIC`. You can use the same source and destination to organize in place. When the destination is a subfolder of the source, the destination subtree is excluded from the scan.

## Terminal mode

The original terminal workflow is available with `--cli`. Run it with no folder arguments for interactive prompts. Terminal mode moves files by default. Add `--copy` to keep the originals.

```sh
python photo_organizer.py --cli --copy "source folder" "destination folder"
```

## Tests

```sh
python -m unittest discover -s tests -v
```

The desktop test needs a graphical session or Xvfb on Linux. The GitHub Actions workflow exercises the sorter and desktop interface on Windows, macOS, and Linux.

## License

This project is licensed under the MIT License.
