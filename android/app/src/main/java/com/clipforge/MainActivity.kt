package com.clipforge

import androidx.compose.foundation.Image
import androidx.compose.ui.res.painterResource
import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle

private val Ink = Color(0xFF0B0B0F)
private val Panel = Color(0xFF16161D)
private val Line = Color(0xFF26262F)
private val Accent = Color(0xFFFFDB45)
private val Muted = Color(0xFF9A9AA8)

class MainActivity : ComponentActivity() {
    private val model: ClipViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        sharedLink()?.let { link -> model.update { it.copy(url = link) } }
        setContent {
            MaterialTheme(
                colorScheme = darkColorScheme(
                    primary = Accent, onPrimary = Ink, background = Ink,
                    surface = Panel, onSurface = Color.White, outline = Line,
                )
            ) { Screen(model) }
        }
    }

    /** Pick up a YouTube link shared from another app. */
    private fun sharedLink(): String? =
        if (intent?.action == Intent.ACTION_SEND)
            intent.getStringExtra(Intent.EXTRA_TEXT)?.trim()?.takeIf { it.startsWith("http") }
        else null
}

@Composable
private fun Screen(model: ClipViewModel) {
    val state by model.state.collectAsStateWithLifecycle()
    val style = state.style
    var tab by remember { mutableIntStateOf(0) }

    Surface(color = Ink) {
        Column(Modifier.fillMaxSize().statusBarsPadding()) {
            Row(
                Modifier.padding(start = 16.dp, top = 12.dp, bottom = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Image(painterResource(R.drawable.clipforge), null, Modifier.size(36.dp))
                Spacer(Modifier.width(6.dp))
                Text("ClipForge", color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 22.sp)
            }
            Text(
                "YouTube link to vertical clip, entirely on this phone",
                color = Muted, fontSize = 13.sp,
                modifier = Modifier.padding(start = 20.dp, bottom = 12.dp),
            )

            TabRow(selectedTabIndex = tab, containerColor = Ink, contentColor = Accent) {
                listOf("Clip", "Hook", "Look", "Batch").forEachIndexed { i, label ->
                    Tab(selected = tab == i, onClick = { tab = i },
                        text = { Text(label, fontSize = 13.sp) })
                }
            }

            Column(
                Modifier.weight(1f).verticalScroll(rememberScrollState())
                    .padding(horizontal = 20.dp, vertical = 16.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                when (tab) {
                    0 -> ClipTab(state, model)
                    1 -> HookTab(state, model)
                    2 -> LookTab(state, model)
                    else -> BatchTab(state, model)
                }
            }

            StatusBar(state, model)
        }
    }
}

@Composable
private fun ClipTab(state: UiState, model: ClipViewModel) {
    Field("YouTube link", state.url, { v -> model.update { it.copy(url = v) } },
        placeholder = "https://www.youtube.com/watch?v=…")
    Row(verticalAlignment = Alignment.CenterVertically) {
        Switch(checked = state.style.openLoop, onCheckedChange = {
            model.setStyle(state.style.copy(openLoop = it))
        })
        Spacer(Modifier.width(12.dp))
        Text("Open loop · teaser + slow replay", color = Color.White, fontSize = 14.sp)
    }
    if (state.style.openLoop) {
        Text("Choose at least 3 seconds. In Hook, type Question? => Answer for a closing line.", color = Muted)
    }
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Box(Modifier.weight(1f)) {
            Field("Start", state.start, { v -> model.update { it.copy(start = v) } },
                placeholder = "00:00:10")
        }
        Box(Modifier.weight(1f)) {
            Field("End", state.end, { v -> model.update { it.copy(end = v) } },
                placeholder = "00:00:40")
        }
    }
    Button(
        onClick = { model.fetch() },
        enabled = !state.busy && state.url.isNotBlank(),
        modifier = Modifier.fillMaxWidth(),
    ) { Text("Fetch section") }

    Button(
        onClick = { model.export() },
        enabled = !state.busy && state.media != null,
        modifier = Modifier.fillMaxWidth(),
    ) { Text("Export 1080 × 1920 MP4") }

    if (state.post.isNotBlank()) {
        Card(colors = CardDefaults.cardColors(containerColor = Panel)) {
            Column(Modifier.padding(14.dp)) {
                Text("Caption and tags", color = Muted, fontSize = 12.sp)
                Spacer(Modifier.height(6.dp))
                SelectionText(state.post)
            }
        }
    }
    state.lastOutput?.let { Text("Saved to $it", color = Muted, fontSize = 12.sp) }
}

@Composable
private fun HookTab(state: UiState, model: ClipViewModel) {
    val style = state.style
    Field("Hook text", style.hook, { v -> model.setStyle(style.copy(hook = v)) },
        placeholder = "Leave blank for no hook", lines = 3)
    Picker("Entrance", style.animation,
        listOf("Reveal", "Fade", "Words", "Static", "Pop")) { model.setStyle(style.copy(animation = it)) }
    Picker("Font", style.font,
        state.fonts.ifEmpty { listOf("Anton", "Archivo Black", "Bebas Neue", "Oswald") }
    ) { model.setStyle(style.copy(font = it)) }
    Field("Highlight word", style.keyword, { v -> model.setStyle(style.copy(keyword = v)) },
        placeholder = "Longest word by default")
    Field("Text colour", style.color, { v -> model.setStyle(style.copy(color = v)) }, placeholder = "#ffffff")
    Field("Accent colour", style.accent, { v -> model.setStyle(style.copy(accent = v)) }, placeholder = "#ffdb45")
    Stepper("Max size", style.size, 24..180, 4) { model.setStyle(style.copy(size = it)) }
    Stepper("Outline", style.outline, 0..12, 1) { model.setStyle(style.copy(outline = it)) }
    Stepper("Horizontal %", style.x, 0..100, 5) { model.setStyle(style.copy(x = it)) }
    Stepper("Vertical %", style.y, 0..100, 5) { model.setStyle(style.copy(y = it)) }
    Stepper("Seconds on screen · 0 = full", style.hold, 0..60, 1) { model.setStyle(style.copy(hold = it)) }
}

@Composable
private fun LookTab(state: UiState, model: ClipViewModel) {
    val style = state.style
    Picker("Framing", style.layout,
        listOf("Auto", "Crop", "Fit", "Blur", "Top / bottom")) { model.setStyle(style.copy(layout = it)) }
    Picker("Export quality", style.quality,
        listOf("Fast", "Balanced", "High")) { model.setStyle(style.copy(quality = it)) }
    Stepper("Crop focus %", style.pan, 0..100, 5) { model.setStyle(style.copy(pan = it)) }
    Stepper("Blur radius", style.blur, 0..35, 1) { model.setStyle(style.copy(blur = it)) }
    Stepper("Push-in %", style.zoom, 0..10, 1) { model.setStyle(style.copy(zoom = it)) }
    Stepper("Contrast %", style.contrast, 80..125, 1) { model.setStyle(style.copy(contrast = it)) }
    Stepper("Music volume %", style.musicVolume, 0..100, 5) { model.setStyle(style.copy(musicVolume = it)) }
    Row(verticalAlignment = Alignment.CenterVertically) {
        Switch(checked = style.normalize, onCheckedChange = { model.setStyle(style.copy(normalize = it)) })
        Spacer(Modifier.width(12.dp))
        Text("Normalize audio", color = Color.White, fontSize = 14.sp)
    }
    Text(
        "Auto Frame, Speaker and Split screen need OpenCV and are desktop only.",
        color = Muted, fontSize = 12.sp,
    )
}

@Composable
private fun BatchTab(state: UiState, model: ClipViewModel) {
    Text(
        "One clip per line: start - end | optional topic",
        color = Muted, fontSize = 13.sp,
    )
    Field("Clips", state.batchRows, { v -> model.update { it.copy(batchRows = v) } },
        placeholder = "00:01:10 - 00:01:40 | morning routine\n00:04:02 - 00:04:35 | the mistake", lines = 7)
    Button(
        onClick = { model.exportBatch() },
        enabled = !state.busy && state.media != null && state.batchRows.isNotBlank(),
        modifier = Modifier.fillMaxWidth(),
    ) { Text("Export all clips") }
}

@Composable
private fun StatusBar(state: UiState, model: ClipViewModel) {
    Surface(color = Panel) {
        Column(Modifier.fillMaxWidth().navigationBarsPadding().padding(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    state.error ?: state.stage,
                    color = if (state.error != null) Color(0xFFFF6B6B) else Color.White,
                    fontSize = 13.sp,
                    modifier = Modifier.weight(1f),
                )
                if (state.busy) {
                    TextButton(onClick = { model.cancel() }) { Text("Cancel") }
                }
            }
            Spacer(Modifier.height(8.dp))
            LinearProgressIndicator(
                progress = { state.progress.coerceIn(0f, 1f) },
                modifier = Modifier.fillMaxWidth(),
                color = Accent,
                trackColor = Line,
            )
        }
    }
}

@Composable
private fun Field(
    label: String,
    value: String,
    onChange: (String) -> Unit,
    placeholder: String = "",
    lines: Int = 1,
) {
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        label = { Text(label, fontSize = 12.sp) },
        placeholder = { Text(placeholder, color = Muted, fontSize = 13.sp) },
        singleLine = lines == 1,
        minLines = lines,
        modifier = Modifier.fillMaxWidth(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Text),
    )
}

@Composable
private fun Picker(label: String, value: String, options: List<String>, onPick: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Column {
        Text(label, color = Muted, fontSize = 12.sp)
        Spacer(Modifier.height(4.dp))
        OutlinedButton(onClick = { open = true }, modifier = Modifier.fillMaxWidth()) {
            Text(value, color = Color.White)
        }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            options.forEach { option ->
                DropdownMenuItem(
                    text = { Text(option) },
                    onClick = { onPick(option); open = false },
                )
            }
        }
    }
}

@Composable
private fun Stepper(label: String, value: Int, range: IntRange, step: Int, onChange: (Int) -> Unit) {
    Column {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(label, color = Muted, fontSize = 12.sp, modifier = Modifier.weight(1f))
            Text("$value", color = Accent, fontSize = 13.sp)
        }
        Slider(
            value = value.toFloat(),
            onValueChange = { onChange((it / step).toInt() * step) },
            valueRange = range.first.toFloat()..range.last.toFloat(),
            colors = SliderDefaults.colors(thumbColor = Accent, activeTrackColor = Accent),
        )
    }
}

@Composable
private fun SelectionText(text: String) {
    androidx.compose.foundation.text.selection.SelectionContainer {
        Text(text, color = Color.White, fontSize = 13.sp)
    }
}
