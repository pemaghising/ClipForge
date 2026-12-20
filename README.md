<p align="center">
  <img src="assets/ClipForge.png" width="104" alt="">
</p>
<h1 align="center">ClipForge</h1>
<p align="center"><strong>Turn timestamps into vertical clips on your own device.</strong></p>
<p align="center">
  <a href="https://github.com/pemaghising/ClipForge/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/pemaghising/ClipForge?style=flat-square&color=7254dc"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-23856d?style=flat-square"></a>
  <a href="https://github.com/pemaghising/ClipForge/releases"><img alt="Available for Intel Mac and Android arm64" src="https://img.shields.io/badge/Intel_Mac_%C2%B7_Android_arm64-303447?style=flat-square"></a>
</p>
<p align="center">
  <a href="https://github.com/pemaghising/ClipForge/releases/download/v1.0.3/ClipForge-1.0.3-Intel.dmg"><strong>Download for Intel Mac</strong></a> ·
  <a href="https://github.com/pemaghising/ClipForge/releases/download/v1.0.3/ClipForge-1.0.2-android-arm64.apk"><strong>Try the Android preview</strong></a> ·
  <a href="docs/guide.md">User guide</a>
</p>

ClipForge takes a local video or an authorized YouTube range and turns it into a **1080 × 1920 MP4** for Shorts, Reels or TikTok. Write an opening line, animate it, and export a whole queue with one style. The desktop editor works offline with local footage.

![ClipForge on macOS with two clips queued and the animated hook editor open beside an Earthrise preview](docs/images/editor.png)

## Open with a highlight

Paste a YouTube link, turn on **Open loop** and choose at least three seconds. ClipForge opens with a teaser, plays the setup and replays the highlight in slow motion. To reveal an answer during the replay, enter `What broke? => The dart!` in **Hook**. [Open loop and batch examples](docs/guide.md#open-loop)

## Choose the frame

**Crop** fills the screen. **Fit** keeps the whole shot. **Blur** fills the margins with a softened copy of the footage. The three previews below came from the same source, rendered with ClipForge.

<p align="center"><img src="docs/images/layouts.gif" width="810" alt="Three animated Earthrise clips side by side, showing Crop, Fit and Blur with different hook colors and entrances"></p>

On Mac, **Auto Frame** follows a face, **Speaker** estimates who’s talking from mouth movement, and **Split screen** stacks two people. Preview the result before exporting, especially when faces overlap.

## Install

| Platform | Download | First launch |
| --- | --- | --- |
| Intel Mac · macOS 10.15.7+ | [DMG 1.0.3](https://github.com/pemaghising/ClipForge/releases/download/v1.0.3/ClipForge-1.0.3-Intel.dmg) | Drag ClipForge into Applications. The app is ad hoc signed. See the included Read Me for first-launch instructions. |
| Android · arm64 · Android 12+ | [APK 1.0.2](https://github.com/pemaghising/ClipForge/releases/download/v1.0.3/ClipForge-1.0.2-android-arm64.apk) | Open the APK in Files. This debug-signed preview has passed host-side engine tests. Physical device testing is pending. |

[Release notes, SHA-256 checksums and source archives](https://github.com/pemaghising/ClipForge/releases/latest)

## Make two clips on Mac

1. Download the six-second [sample video](demo.mp4) and open it with **Local file**.
2. Click **Paste batch** and enter two ranges. The text after each bar gives the hook generator a topic.

   ```text
   00:00 - 00:03 | Color in motion
   00:03 - 00:06 | Spot the difference
   ```

3. Select a clip. In **Hook**, edit the wording, highlight a word and choose an entrance. Drag the text in the preview to position it.
4. Use **Render preview** to check motion and sound. Choose **Output folder**, then **Export all**.

Each desktop clip gets its own folder with `clip.mp4`, `cover.jpg`, `post.txt` and `edit.json`. The post includes suggested copy and tags. Clips use H.264 video and AAC audio when present.

For a long YouTube video, enter **In** and **Out** and choose **Download range**. The editor keeps the original timestamps. Use **Full video** when the clips are far apart. Only download footage you have permission to reuse.

## How it works

- **Local editing.** FFmpeg handles video and audio. Local templates use your topic, source title and chapters to suggest hooks and post text. Hooks are editable titles. ClipForge has no speech transcription or automatic subtitles.
- **Network access.** YouTube search, comments and downloads use the network. Editing requires no ClipForge account, API key or cloud rendering service.
- **Two interfaces.** The Mac editor uses PySide6. The Android preview uses Jetpack Compose and Chaquopy to run the shared Python engine. On Android, share a YouTube link to ClipForge, fetch the section and export on the phone.

[See pacing and branding controls](docs/guide.md#auto-frame) · [Learn Auto Produce](docs/guide.md#auto-produce-options) · [Build from source](docs/guide.md#develop-and-build-the-dmg)

## Contribute

[Report a reproducible bug](https://github.com/pemaghising/ClipForge/issues/new/choose) or [read the contribution guide](CONTRIBUTING.md). Android device reports are especially helpful. Include the phone model, Android version and the last step that worked.

## License and credits

ClipForge’s original source code is available under the [MIT License](LICENSE). [Third-party notices](docs/third-party.md) cover the bundled tools, fonts, model and audio.

Screenshots and previews use a slow zoom over [Earthrise, Apollo 8](https://commons.wikimedia.org/wiki/File:NASA-Apollo8-Dec24-Earthrise.jpg), photographed by William Anders, NASA.
