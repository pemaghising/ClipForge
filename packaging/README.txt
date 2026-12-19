ClipForge 1.0.0 for Intel Mac
Requires macOS 11 Big Sur or newer.

1. Drag ClipForge to Applications.
2. Open ClipForge from Applications. If macOS blocks the first launch,
   open System Preferences > Security & Privacy > General (Big Sur),
   or System Settings > Privacy & Security (Ventura), and use Open Anyway.
   Open the app only if you trust the copy you received.
3. Choose Local file to edit offline or paste a YouTube URL for footage
   you are authorized to download and reuse.

The app includes Python, Qt, FFmpeg, yt-dlp, and QuickJS. The editor,
preview, and export run locally. YouTube features require Internet access.
Settings and the source cache are under ~/Library/Application Support/ClipForge.
The default output folder is ~/Movies/ClipForge.

FFmpeg and x264 are distributed under the GPL. The Sources folder on this
disk image contains their source archives, the QuickJS source archive,
and the script used to build them.

Qt and PySide6 6.7.3 are distributed under LGPLv3. Their libraries are
dynamically loaded from ClipForge.app/Contents/Resources/python. You can
replace those libraries with compatible builds. If modifying the bundle,
re-sign your copy with codesign --force --deep --sign - ClipForge.app.
Qt source: https://download.qt.io/archive/qt/6.7/6.7.3/submodules/
The included Qt frameworks are from qtbase and qtmultimedia.
PySide6 and Shiboken source: https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v6.7.3
License texts and notices are in Contents/Resources/Notices and in the
bundled Python packages. OpenCV 4.8.1 sources and wheel build instructions
are at https://github.com/opencv/opencv-python/tree/78
Third-party notices for that wheel are in the cv2 package.
