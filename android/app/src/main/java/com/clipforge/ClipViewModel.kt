package com.clipforge

import android.app.Application
import android.content.Context
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File

/** Every styling control the Android UI exposes, mirroring the desktop app. */
data class Style(
    val preset: String = "Viral Hook",
    val hook: String = "",
    val layout: String = "Auto",
    val font: String = "Anton",
    val animation: String = "Reveal",
    val color: String = "#ffffff",
    val accent: String = "#ffdb45",
    val keyword: String = "",
    val size: Int = 104,
    val outline: Int = 5,
    val x: Int = 50,
    val y: Int = 17,
    val hold: Int = 3,
    val zoom: Int = 0,
    val pan: Int = 50,
    val blur: Int = 12,
    val contrast: Int = 100,
    val openLoop: Boolean = false,
    val normalize: Boolean = true,
    val quality: String = "Balanced",
    val musicVolume: Int = 10,
) {
    fun toJson(): String = JSONObject().apply {
        put("open_loop", openLoop)
        put("hook", hook); put("layout", layout); put("font", font)
        put("nepali_font", "Noto Sans Devanagari")
        put("animation", animation); put("color", color); put("accent", accent)
        put("keyword", keyword); put("size", size); put("outline", outline)
        put("x", x); put("y", y); put("hold", hold); put("zoom", zoom)
        put("pan", pan); put("blur", blur); put("contrast", contrast)
        put("normalize", normalize); put("quality", quality)
        put("music", ""); put("music_volume", musicVolume)
        put("frame_zoom", 0); put("preserve_case", false)
    }.toString()
}

data class UiState(
    val url: String = "",
    val start: String = "00:00:10",
    val end: String = "00:00:40",
    val batchRows: String = "",
    val style: Style = Style(),
    val media: String? = null,
    val stage: String = "Ready",
    val progress: Float = 0f,
    val busy: Boolean = false,
    val suggestedHook: String = "",
    val suggestedQuestion: String = "",
    val post: String = "",
    val lastOutput: String? = null,
    val error: String? = null,
    val fonts: List<String> = emptyList(),
)

class ClipViewModel(app: Application) : AndroidViewModel(app) {
    private val _state = kotlinx.coroutines.flow.MutableStateFlow(UiState())
    val state = _state

    private val prefs = app.getSharedPreferences("clipforge", Context.MODE_PRIVATE)

    init {
        viewModelScope.launch(Dispatchers.IO) {
            Engine.start(getApplication())
            val saved = prefs.getString("style", null)
            val fonts = runCatching {
                org.json.JSONArray(Engine.fonts()).let { a -> List(a.length()) { a.getString(it) } }
            }.getOrDefault(emptyList())
            _state.value = _state.value.copy(
                fonts = fonts,
                style = saved?.let { restore(it) } ?: _state.value.style,
                stage = "Ready",
            )
        }
    }

    private val listener = object : ProgressListener {
        override fun onProgress(stage: String, value: Double) {
            _state.value = _state.value.copy(stage = stage, progress = value.toFloat() / 100f)
        }
    }

    fun update(block: (UiState) -> UiState) { _state.value = block(_state.value) }

    fun setStyle(style: Style) {
        val current = _state.value
        val switched = current.style.openLoop != style.openLoop
        val automatic = style.hook == current.suggestedHook || style.hook == current.suggestedQuestion
        val next = if (switched && automatic) {
            style.copy(hook = if (style.openLoop) current.suggestedQuestion else current.suggestedHook)
        } else style
        _state.value = current.copy(style = next)
        prefs.edit().putString("style", style.toJson()).apply()
    }

    private fun restore(json: String): Style {
        val o = JSONObject(json)
        val d = Style()
        return d.copy(
            layout = o.optString("layout", d.layout),
            font = o.optString("font", d.font),
            animation = o.optString("animation", d.animation),
            color = o.optString("color", d.color),
            accent = o.optString("accent", d.accent),
            size = o.optInt("size", d.size),
            outline = o.optInt("outline", d.outline),
            x = o.optInt("x", d.x), y = o.optInt("y", d.y),
            hold = o.optInt("hold", d.hold), zoom = o.optInt("zoom", d.zoom),
            pan = o.optInt("pan", d.pan), blur = o.optInt("blur", d.blur),
            contrast = o.optInt("contrast", d.contrast),
            openLoop = o.optBoolean("open_loop", false),
            normalize = o.optBoolean("normalize", d.normalize),
            quality = o.optString("quality", d.quality),
            musicVolume = o.optInt("music_volume", d.musicVolume),
        )
    }

    private fun run(work: suspend () -> Unit) = viewModelScope.launch {
        _state.value = _state.value.copy(busy = true, error = null, progress = 0f)
        try {
            withContext(Dispatchers.IO) { work() }
        } catch (e: Throwable) {
            _state.value = _state.value.copy(error = e.message ?: e.toString(), stage = "Failed")
        } finally {
            _state.value = _state.value.copy(busy = false)
        }
    }

    fun fetch() = run {
        val s = _state.value
        val media = Engine.fetch(s.url.trim(), "1080", s.start, s.end, listener)
        val suggestion = JSONObject(Engine.suggest(media, s.start, s.end, 0))
        _state.value = _state.value.copy(
            media = media,
            stage = "Clip ready",
            post = suggestion.getString("post"),
            suggestedHook = suggestion.getString("hook"),
            suggestedQuestion = suggestion.getString("question"),
            style = _state.value.style.let { style ->
                if (style.hook.isBlank() || style.hook == s.suggestedHook || style.hook == s.suggestedQuestion) {
                    style.copy(hook = suggestion.getString(if (style.openLoop) "question" else "hook"))
                } else style
            },
        )
    }

    fun export() = run {
        val s = _state.value
        val media = s.media ?: throw IllegalStateException("Fetch the clip first")
        val folder = File(getApplication<Application>().getExternalFilesDir(null), "ClipForge")
        folder.mkdirs()
        val out = File(folder, "clip-${System.currentTimeMillis()}.mp4")
        Engine.export(media, s.start, s.end, s.style.toJson(), out.absolutePath, listener)
        _state.value = _state.value.copy(
            stage = "Saved ${out.name}", progress = 1f, lastOutput = out.absolutePath,
        )
    }

    fun exportBatch() = run {
        val s = _state.value
        val media = s.media ?: throw IllegalStateException("Fetch the source first")
        val folder = File(getApplication<Application>().getExternalFilesDir(null), "ClipForge")
        folder.mkdirs()
        val result = JSONObject(
            Engine.exportBatch(media, s.batchRows, folder.absolutePath, s.style.toJson(), listener)
        )
        _state.value = _state.value.copy(
            stage = "Exported ${result.getInt("count")} clips", progress = 1f,
        )
    }

    fun cancel() = viewModelScope.launch(Dispatchers.IO) { Engine.cancel() }
}
