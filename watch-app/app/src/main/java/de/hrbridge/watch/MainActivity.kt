package de.hrbridge.watch

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.os.Build
import android.os.Bundle
import android.text.InputType
import android.util.TypedValue
import android.view.Gravity
import android.view.inputmethod.EditorInfo
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/**
 * Single screen: current BPM, status line, Start/Stop, target PC and transport.
 * The layout is built in code to keep the app free of extra dependencies.
 * UI strings are German for now.
 */
class MainActivity : Activity() {

    private lateinit var bpmView: TextView
    private lateinit var statusView: TextView
    private lateinit var toggle: Button
    private lateinit var targetEdit: EditText
    private lateinit var viaButton: Button

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        applyExtras(intent)
        setContentView(buildLayout())
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        applyExtras(intent)
        targetEdit.setText(Prefs.target(this))
        viaButton.text = viaText()
    }

    /**
     * Optional configuration over adb, e.g.:
     * adb shell am start -n de.hrbridge.watch/.MainActivity --es target 192.168.1.10:5555 --es via phone
     */
    private fun applyExtras(i: Intent?) {
        i?.getStringExtra("target")?.let { Prefs.setTarget(this, it) }
        i?.getStringExtra("via")?.takeIf { it == "wifi" || it == "phone" }?.let { Prefs.setVia(this, it) }
    }

    private fun viaText() =
        if (Prefs.via(this) == "wifi") "Weg: WLAN direkt" else "Weg: über Handy"

    override fun onResume() {
        super.onResume()
        HeartRateService.listener = { s -> runOnUiThread { render(s) } }
        render(HeartRateService.state)
    }

    override fun onPause() {
        HeartRateService.listener = null
        super.onPause()
    }

    private fun render(s: HeartRateService.State) {
        bpmView.text = if (s.running && s.bpm > 0) s.bpm.toString() else "--"
        statusView.text = when {
            !s.running -> "Gestoppt"
            s.error != null -> "Fehler: ${s.error}"
            !s.online -> if (Prefs.via(this) == "wifi") "Warte auf WLAN …" else "Warte auf Netz …"
            Prefs.via(this) == "phone" && !s.tcp -> "${s.net}: verbinde TCP …"
            s.bpm <= 0 -> "${s.net}: kein Hautkontakt"
            else -> "${s.net} · ${if (Prefs.via(this) == "phone") "TCP" else "UDP"} · ${s.sent}"
        }
        toggle.text = if (s.running) "Stopp" else "Start"
        targetEdit.isEnabled = !s.running
        viaButton.isEnabled = !s.running
    }

    private fun onToggle() {
        if (HeartRateService.state.running) {
            stopService(Intent(this, HeartRateService::class.java))
            return
        }
        val entered = targetEdit.text.toString().trim()
        if (entered.isEmpty()) {
            statusView.text = "Erst die IP des PCs eintragen"
            targetEdit.requestFocus()
            return
        }
        if (!Prefs.setTarget(this, entered)) {
            statusView.text = "Ungültiges Ziel (IP:Port)"
            return
        }
        val missing = requiredPermissions().filter {
            checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED
        }
        if (missing.isEmpty()) startMeasuring() else requestPermissions(missing.toTypedArray(), 1)
    }

    private fun requiredPermissions(): List<String> = buildList {
        add(Manifest.permission.BODY_SENSORS)
        if (Build.VERSION.SDK_INT >= 33) add(Manifest.permission.POST_NOTIFICATIONS)
    }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(code, perms, results)
        if (checkSelfPermission(Manifest.permission.BODY_SENSORS) == PackageManager.PERMISSION_GRANTED) {
            startMeasuring()
        } else {
            statusView.text = "Ohne Sensor-Berechtigung geht es nicht"
        }
    }

    private fun startMeasuring() {
        startForegroundService(Intent(this, HeartRateService::class.java))
    }

    private fun dp(v: Int) = TypedValue.applyDimension(
        TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), resources.displayMetrics
    ).toInt()

    private fun buildLayout(): ScrollView {
        bpmView = TextView(this).apply {
            text = "--"
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 44f)
            typeface = Typeface.DEFAULT_BOLD
            setTextColor(Color.rgb(0xE5, 0x39, 0x50))
            gravity = Gravity.CENTER
        }
        val unit = TextView(this).apply {
            text = "BPM"
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            gravity = Gravity.CENTER
        }
        statusView = TextView(this).apply {
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            gravity = Gravity.CENTER
            setPadding(0, dp(6), 0, dp(6))
        }
        toggle = Button(this).apply { setOnClickListener { onToggle() } }
        val label = TextView(this).apply {
            text = "PC (IP:Port)"
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
            gravity = Gravity.CENTER
            setPadding(0, dp(8), 0, 0)
        }
        targetEdit = EditText(this).apply {
            setText(Prefs.target(this@MainActivity))
            hint = "192.168.1.10:5555"
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            gravity = Gravity.CENTER
            isSingleLine = true
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            imeOptions = EditorInfo.IME_ACTION_DONE
        }
        viaButton = Button(this).apply {
            text = viaText()
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            setOnClickListener {
                val c = this@MainActivity
                Prefs.setVia(c, if (Prefs.via(c) == "wifi") "phone" else "wifi")
                text = viaText()
            }
        }
        val column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(dp(24), dp(28), dp(24), dp(40))
            addView(bpmView)
            addView(unit)
            addView(statusView)
            addView(toggle)
            addView(label)
            addView(targetEdit)
            addView(viaButton)
        }
        return ScrollView(this).apply {
            isFillViewport = true
            addView(column)
        }
    }
}
