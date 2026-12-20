# Contributing to ClipForge

For a first change, use the six-second [demo](demo.mp4). It lets reviewers reproduce an edit without signing in or downloading footage from YouTube.

1. Follow the [desktop setup](docs/guide.md#develop-and-build-the-dmg) or [Android build instructions](docs/guide.md#android-apk).
2. Create a branch for one fix or feature. Mention which platform you tested.
3. Run the relevant checks from the repository root. Include the results in your pull request.

| Change | Check |
| --- | --- |
| Framing, text or export | `.runtime/bin/python test_render.py` |
| Ranges, silent footage or cancellation | `.runtime/bin/python test_edges.py` |
| Cuts, replay or audio timing | `.runtime/bin/python test_production.py` |
| Mac interface or queue | `.runtime/bin/python smoke.py` in a desktop session |
| Shared Android engine | `.runtime/bin/python packaging/test-android-bridge.py` on the host |
| Android interface | Build the APK and describe the device and Android version used for testing |

For visual changes, include a screenshot or short example using footage you can share. Remove personal paths, private URLs, cookies and credentials from logs and images. Keep generated installers out of Git.
