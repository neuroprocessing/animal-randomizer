
# Third-party software notices

Neuroprocessing Randomizer is licensed under GPL-3.0-only. The Windows build pins all Python distributions in `requirements-windows-build.txt`. The release output inventories installed distributions, wheel licence records and bundled native libraries. The portable and onedir builds are for local evaluation pending the distribution review.

## PyQt, Qt and native components

PyQt6 6.10.0 is copyright Riverbank Computing Limited. The installed binding uses GPL-3.0-only. PyQt6-Qt6 supplies the Qt 6.10.0 libraries. Review the licenses of the actual Qt modules, plugins and their embedded third-party code. The Qt wheel’s general license description does not identify every binary obligation. [Riverbank licensing](https://www.riverbankcomputing.com/software/pyqt/intro/) · [Qt obligations](https://www.qt.io/development/open-source-lgpl-obligations)

Before public redistribution, assemble matching corresponding source and build or installation scripts for the covered code, including first-party source, the exact PyQt bindings, applicable SIP and Qt sources, bundled components, patches, and build configuration. Include applicable license texts and notices. If relying on LGPL provisions for Qt, verify the recipient can replace the libraries and run the modified version. Evaluate each format separately, including the portable executable’s embedded libraries. Record how recipients obtain the corresponding source under an applicable distribution option. [GPLv3 §6](https://www.gnu.org/licenses/gpl-3.0.html#section6) · [Qt licensing FAQ](https://www.qt.io/faq/qt-open-source-licensing)

Review the Python runtime, NumPy’s native BLAS and compiler runtime components, and any bundled Windows runtime DLLs against their respective terms. PyInstaller’s bootloader exception does not replace the terms of software packaged with it. [PyInstaller license](https://pyinstaller.org/en/stable/license.html)

## Other dependencies

Pandas, NumPy and their dependencies retain their copyright and license notices. Preserve notices from each exact installed wheel, including any notices concerning bundled native code. Where metadata lacks a precise license identifier, use the license texts and upstream records for the exact release.
