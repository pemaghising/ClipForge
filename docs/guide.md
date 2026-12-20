# ClipForge user and build guide

## Install on an Intel Mac

1. Open `ClipForge-1.0.3-Intel.dmg` from the GitHub release.
2. Drag **ClipForge** to **Applications**, then open the copied app. The disk image includes first-launch instructions and third-party notices.
3. Use **Local file** to edit offline or paste an authorized YouTube URL.

The minimum is macOS 10.15.7 Catalina. The DMG includes Python, Qt, FFmpeg, ffprobe, yt-dlp and QuickJS. macOS may ask you to approve the app on first launch because this build is ad hoc signed. For Catalina, see **System Preferences → Security & Privacy → General**.

## First edit

1. Paste an HTTPS YouTube link for footage you have permission to download and reuse. Enter **In** and **Out** in seconds or HH:MM:SS.sss and click **Download range**. That downloads the section for editing and keeps the original video timestamps. The downloader may read extra data near the cut to align it. Cached sections limit editing to the downloaded range. Use **Full video** to download the complete source for clips spread across the video, or **Local file** to open footage you already have.
2. Enter a topic before customizing text. Changing the topic regenerates the hook and post. Suggestions come from local templates, the source title and available chapter headings. Check them before posting.
3. Choose a style. Hook controls adjust the text, font, hex colors and timing. Drag on the layout to reposition. Leave the hook empty to disable it. The layout updates after a brief pause. Render preview generates a looping 360 × 640 movie for playback and scrubbing.
4. Choose Output folder or use ~/Movies/ClipForge. Export clip makes a fresh folder with clip.mp4, cover.jpg, post.txt and edit.json. Original silent videos stay silent unless you add music.
5. Save project for later. Project files reference local media. Keep the original files and cached downloads. Only open trusted projects. Preferences save when you close the window.

## Open loop

1. Enable **Open loop** under the YouTube link on Mac or Android. Choose a range of at least three seconds that includes the setup and the payoff.
2. In **Hook**, enter a question. Add `=>` and an optional closing line to show the answer over the replay. For example, `प्रियंका किन झस्किइन्? => डार्ट नै भाँचियो!`.
3. On Mac, use **Render preview** to check the selected moment. Adjust the range if needed. Export when the timing feels right.

ClipForge plays a teaser, the selected range and a slow replay. It blends the ending back into the opening. The Mac editor looks for visible reactions first. Both platforms can use an audio peak or fall back to a point three quarters through the selection.

In Mac **Auto Produce**, enable **Open loop** to use the replay in place of an ending meme. Paste the YouTube link followed by one line per clip, such as `00:10 - 00:22 | What broke? => The dart!`.

## Batch editing

Paste batch accepts lines like these with optional topic text.

    0 - 2.5 | How colors work
    00:03 - 00:06 | A second example

Select queue entries to edit them. Switching entries or exporting saves the current edits. Add range creates another entry from the current fields, preserving the previous stored entry. Export all processes the queue sequentially. Cancel keeps completed clips. If a job fails, check the output folder for completed jobs and export the failed entry separately.

## Develop and build the DMG

For a checkout, run `./Launch.command` with uv, FFmpeg with ffprobe, and Deno on your PATH. The launcher creates `.runtime` using Python 3.11 and `requirements.txt`. Logs from the installed app are in `~/Library/Logs/ClipForge.log`. Preferences and downloaded sources are in `~/Library/Application Support/ClipForge`.

On an Intel Mac with Xcode Command Line Tools, uv and pkg-config, run `./package.sh`. The first build downloads dependencies and compiles FFmpeg, OpenCV and QuickJS. The script checks the deployment target of the included Intel binaries and writes the DMG and SHA-256 checksum to `dist/`. Update the macOS dependency lock with the command in the header of `packaging/requirements-macos.txt` when dependencies change. The DMG uses packaging/catalina.in for Qt 6.4.3 and builds OpenCV from source because newer wheels require macOS 11.

After building, run `./packaging/test-dmg.sh` from the repository root in a graphical session. It mounts the DMG, copies the app to a temporary folder, checks its signature and minimum OS, then runs playback, batch and export tests using the bundled tools.

Run from this directory with the desktop session active.

    .runtime/bin/python test_render.py
    .runtime/bin/python test_edges.py
    .runtime/bin/python test_production.py
    .runtime/bin/python smoke.py

The first test refreshes sample.mp4 using synthetic demo.mp4. The smoke test opens a temporary editor window. The media pipeline attempts H.264 VideoToolbox first and retries with two-thread libx264 veryfast. Blur runs at 180 × 320. Each export is probed before publication. Export speed and memory vary with source resolution. Use short selections for quick previews.

## Auto Frame

![ClipForge desktop editor with the Edit tab open, showing pacing, sound and branding controls](images/pacing.png)

Choose your preset first, then select **Style → Framing → Auto Frame**. At 0% extra zoom, the crop already fills the vertical canvas. Increase Auto Frame zoom for a closer view. Render preview to see the camera follow faces. The first pass samples small frames locally using OpenCV YuNet. Preview and export reuse the same tracking data while the project is open.

With several faces visible, the crop favors a prominent face near the previous position. It holds position through missed detections and uses Crop focus if the entire clip has no visible face. It does not analyze speech.

## Studio workflow

1. **Search** accepts English and Nepali queries. Choose Trending Nepal to rank recent Nepal-related results by estimated age and views. Hidden gems inspects up to five results for views relative to followers and likes. Scores are local estimates out of 100. Upload times can be approximate. Watchlist checks the selected saved creator's latest uploads on demand.
2. **Comments** checks up to 60 top comments for timestamps, combines those with chapters, and proposes 30 seconds per comment. Use Watch to review the moment. **Edit → Find reaction moments** checks visible mouth movement and audio peaks in the loaded selection. Selecting a suggestion sets a shorter range and opens a preview.
3. **Style → Speaker** estimates the speaker from mouth movement. **Split screen** stacks two visible people. A clip with no detected pair falls back to Fit. Use Auto Frame for individual close-ups. All tracking runs on reduced-size frames.
4. **Hook → Preview hook** renders up to four seconds. **Edit** controls pause trimming, jump cuts, punch-ins, slowed replay, a blended loop, voice cleanup, logo, username and cover frame. Fast jump cuts use a shorter silence threshold. Replay adds up to two seconds. Loop blends the opening third of a second into the ending. Check the rendered preview for timing. Save named style stores branding with your typography.
5. **Auto Produce** accepts one authorized YouTube URL and several lines like `03:30 - 04:05 | Custom hook`. Leave the hook blank to use the chapter or title. It reuses cached ranges when possible and exports one at a time. Auto Produce defaults to Top / bottom. The upper panel shows the left side and the lower panel shows the right side with a small overlap on landscape footage. The hook sits on the seam. Choose Use editor settings for other layouts. Automatic pacing cleans up audio and trims pauses.

Local processing uses no speech recognition or subtitles. Reaction suggestions and speaker switches are estimates. Review them before publishing. Run `.runtime/bin/python test_production.py` for the combined audio and video timing check.

### Auto Produce options

- **Framing:** Top / bottom, Split screen (faces), Full video on black, Full video on blur, or editor settings.
- **Ending meme:** built-in reactions (😂 हाहाहा, 🤣 LOL, 💀 I'm dead, 😳 Wait what?, 😐 Bruh) or any GIF/MP4/PNG placed in `~/Movies/ClipForge/Memes`.
- **Meme sound:** Auto picks a match (laugh, ba-dum-tss, boom, record scratch, sad trombone). Override it or choose No sound. GIF/MP4 memes keep their own audio. Sources are listed in `assets/sfx/CREDITS.txt`.
- **Show hook text:** turn off for a clean video; the hook still goes into `post.txt`.
- Pause trimming cuts sound and picture at identical timestamps, so lip sync is preserved.

## Android (APK)

`android/` holds a Chaquopy app that runs the same `engine.py` on the phone, with
its own arm64 build of FFmpeg and ffprobe. Video rendering runs on the device. Downloading a range contacts YouTube.

```sh
packaging/build-android-tools.sh .android-build 8   # FFmpeg + x264 for arm64-v8a
packaging/build-apk.sh debug                        # -> release/ClipForge-1.0.2-android-arm64.apk
.runtime/bin/python packaging/test-android-bridge.py # engine checks on the Android code path
```

The build needs a JDK 17, the Android SDK with NDK 26, and Gradle 8.7; set
`JAVA_HOME`, `ANDROID_HOME` and `ANDROID_NDK` if they are not under
`~/android-toolchain`.

The APK targets arm64 phones running Android 12 or later. Auto Frame, Speaker and Split screen use OpenCV on the desktop. The Android build uses CPU encoding with libx264.
