package com.clipforge

import android.content.Context
import com.chaquo.python.PyObject
import com.chaquo.python.android.AndroidPlatform
import java.io.File

/** Progress callback handed to the Python engine; Chaquopy proxies it by name. */
interface ProgressListener {
    fun onProgress(stage: String, value: Double)
}

/**
 * Owns the Python side of the app: starts the interpreter, makes the bundled
 * command line tools runnable, and exposes the engine as suspendable calls.
 */
object Engine {
    private lateinit var bridge: PyObject
    @Volatile private var started = false

    @Synchronized
    fun start(context: Context) {
        if (started) return
        if (!com.chaquo.python.Python.isStarted()) {
            com.chaquo.python.Python.start(AndroidPlatform(context))
        }
        val tools = linkTools(context)
        val fonts = unpackFonts(context)
        val movies = File(context.getExternalFilesDir(null), "Movies").apply { mkdirs() }
        bridge = com.chaquo.python.Python.getInstance().getModule("cfbridge")
        bridge.callAttr(
            "configure",
            context.filesDir.absolutePath,
            tools.absolutePath,
            fonts.absolutePath,
            movies.absolutePath,
        )
        started = true
    }

    /**
     * Android blocks executing files from writable app storage, so the binaries
     * ship as `lib*.so` inside the APK and are reached through symlinks that
     * point back into the read-only native library directory.
     */
    private fun linkTools(context: Context): File {
        val nativeDir = File(context.applicationInfo.nativeLibraryDir)
        val bin = File(context.filesDir, "bin").apply { mkdirs() }
        for (name in listOf("ffmpeg", "ffprobe", "qjs")) {
            val target = File(nativeDir, "lib$name.so")
            val link = File(bin, name)
            if (!target.exists()) continue
            if (link.exists()) link.delete()
            android.system.Os.symlink(target.absolutePath, link.absolutePath)
        }
        return bin
    }

    /** Copy the bundled TTFs out of assets so Pillow can open them by path. */
    private fun unpackFonts(context: Context): File {
        val dir = File(context.filesDir, "fonts").apply { mkdirs() }
        for (name in context.assets.list("fonts").orEmpty()) {
            val out = File(dir, name)
            if (out.exists() && out.length() > 0) continue
            context.assets.open("fonts/$name").use { input ->
                out.outputStream().use { input.copyTo(it) }
            }
        }
        return dir
    }

    fun presets(): String = bridge.callAttr("presets").toString()

    fun fonts(): String = bridge.callAttr("fonts").toString()

    fun cancel() { if (started) bridge.callAttr("cancel") }

    fun fetch(url: String, quality: String, start: String, end: String, listener: ProgressListener): String =
        bridge.callAttr("fetch", url, quality, start, end, listener).toString()

    fun suggest(media: String, start: String, end: String, index: Int): String =
        bridge.callAttr("suggest", media, start, end, index).toString()

    fun export(media: String, start: String, end: String, style: String, out: String, listener: ProgressListener): String =
        bridge.callAttr("export", media, start, end, style, out, listener).toString()

    fun exportBatch(media: String, rows: String, folder: String, style: String, listener: ProgressListener): String =
        bridge.callAttr("export_batch", media, rows, folder, style, listener).toString()
}
