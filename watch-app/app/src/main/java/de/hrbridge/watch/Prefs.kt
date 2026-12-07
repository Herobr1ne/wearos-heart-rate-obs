package de.hrbridge.watch

import android.content.Context

/**
 * Persistent settings: target PC (host and port) and transport.
 * The build-time defaults come from gradle.properties (pcHost / pcPort);
 * pcHost is empty by default, so the user has to enter the PC's IP once.
 */
object Prefs {
    private fun sp(c: Context) = c.getSharedPreferences("cfg", Context.MODE_PRIVATE)

    fun host(c: Context): String = sp(c).getString("host", null) ?: BuildConfig.PC_HOST
    fun port(c: Context): Int = sp(c).getInt("port", BuildConfig.PC_PORT)

    /** "host:port", or "" while no host has been configured yet. */
    fun target(c: Context): String = host(c).let { if (it.isBlank()) "" else "$it:${port(c)}" }

    /** "wifi" = straight over Wi-Fi, "phone" = watch's default network (Bluetooth via the phone). */
    fun via(c: Context): String = sp(c).getString("via", "wifi") ?: "wifi"
    fun setVia(c: Context, v: String) = sp(c).edit().putString("via", v).apply()

    /** Accepts "192.168.1.10" or "192.168.1.10:5555". Returns false if the value is invalid. */
    fun setTarget(c: Context, value: String): Boolean {
        val v = value.trim()
        if (v.isEmpty()) return false
        val host: String
        var port = port(c)
        val idx = v.lastIndexOf(':')
        if (idx > 0) {
            host = v.substring(0, idx)
            port = v.substring(idx + 1).toIntOrNull()?.takeIf { it in 1..65535 } ?: return false
        } else {
            host = v
        }
        if (host.isBlank()) return false
        sp(c).edit().putString("host", host).putInt("port", port).apply()
        return true
    }
}
