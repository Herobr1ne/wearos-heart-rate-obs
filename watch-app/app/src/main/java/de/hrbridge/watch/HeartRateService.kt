package de.hrbridge.watch

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.PowerManager
import android.os.SystemClock
import java.io.OutputStream
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket

/**
 * Reads the watch's heart rate sensor and sends a small JSON message to the PC
 * once per second: {"bpm":72,"acc":3,"seq":123,"age":0.4,"via":"phone"}
 *
 * Two transports (Prefs.via), switchable in the app:
 *  - "wifi":  explicitly requests Wi-Fi and sends **UDP** datagrams straight to
 *             the PC. No connection setup; losing a datagram now and then does
 *             not matter at one value per second.
 *  - "phone": requests nothing and follows the watch's default network. While
 *             the watch is paired with a phone this is the Bluetooth proxy of
 *             the companion app. Sends over **TCP** (one JSON line per value):
 *             the Wear OS / Samsung proxy forwards TCP into the home network
 *             reliably, UDP is not guaranteed. Saves the battery the watch's
 *             Wi-Fi radio would otherwise use.
 */
class HeartRateService : Service(), SensorEventListener {

    data class State(
        val running: Boolean = false,
        val bpm: Int = 0,
        val accuracy: Int = 0,
        val net: String? = null,       // label of the network in use, null = offline
        val tcp: Boolean = false,      // TCP connection to the PC is established
        val sent: Long = 0,
        val error: String? = null,
    ) {
        val online get() = net != null
    }

    companion object {
        private const val CHANNEL = "hr"
        private const val NOTIF_ID = 1
        private const val SEND_INTERVAL_MS = 1000L
        private const val TCP_RETRY_MS = 5000L

        @Volatile var state = State()
            private set
        @Volatile var listener: ((State) -> Unit)? = null

        private fun update(f: (State) -> State) {
            state = f(state)
            listener?.invoke(state)
        }

        /** Short label for the status line (UI text is German). */
        fun label(caps: NetworkCapabilities?): String = when {
            caps == null -> "Netz"
            caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "WLAN"
            caps.hasTransport(NetworkCapabilities.TRANSPORT_BLUETOOTH) -> "Bluetooth (Handy)"
            caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "Mobilfunk"
            else -> "Netz"
        }
    }

    private lateinit var sensorManager: SensorManager
    private lateinit var connectivity: ConnectivityManager
    private lateinit var wakeLock: PowerManager.WakeLock
    private lateinit var netThread: HandlerThread
    private lateinit var net: Handler
    private lateinit var tcpThread: HandlerThread
    private lateinit var tcpHandler: Handler
    private var via = "wifi"

    // Used on netThread only
    private var udp: DatagramSocket? = null
    private var target: InetAddress? = null
    private var targetHost: String? = null
    private var seq = 0L

    // Network the sockets are bound to (read by both threads)
    @Volatile private var network: Network? = null

    // Used on tcpThread only
    private var tcp: Socket? = null
    private var tcpOut: OutputStream? = null
    private var tcpNextTry = 0L

    @Volatile private var bpm = 0
    @Volatile private var accuracy = 0
    @Volatile private var lastSensorAt = 0L

    private val networkCallback = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(n: Network) {
            net.post { useNetwork(n, label(connectivity.getNetworkCapabilities(n))) }
        }

        override fun onCapabilitiesChanged(n: Network, caps: NetworkCapabilities) {
            if (n == network) update { it.copy(net = label(caps)) }
        }

        override fun onLost(n: Network) {
            net.post {
                if (n == network) {
                    udp?.close(); udp = null
                    network = null
                    target = null
                    tcpHandler.post { closeTcp() }
                    update { it.copy(net = null, tcp = false) }
                }
            }
        }
    }

    private val sendLoop = object : Runnable {
        override fun run() {
            send()
            net.postDelayed(this, SEND_INTERVAL_MS)
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        sensorManager = getSystemService(SensorManager::class.java)
        connectivity = getSystemService(ConnectivityManager::class.java)
        via = Prefs.via(this)

        startForeground(NOTIF_ID, buildNotification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_HEALTH)

        wakeLock = getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "HRBridge:measure")
            .apply { acquire() }

        netThread = HandlerThread("hr-net").apply { start() }
        net = Handler(netThread.looper)
        tcpThread = HandlerThread("hr-tcp").apply { start() }
        tcpHandler = Handler(tcpThread.looper)

        update { State(running = true) }

        val sensor = sensorManager.getDefaultSensor(Sensor.TYPE_HEART_RATE)
        if (sensor == null) {
            update { it.copy(error = "Kein Pulssensor gefunden") }
        } else {
            sensorManager.registerListener(this, sensor, SensorManager.SENSOR_DELAY_NORMAL)
        }

        if (via == "wifi") {
            // Request Wi-Fi explicitly: otherwise Wear OS prefers the Bluetooth link to the phone.
            val request = NetworkRequest.Builder()
                .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
                .build()
            connectivity.requestNetwork(request, networkCallback)
        } else {
            // Request nothing, just follow the default network (usually the phone's Bluetooth proxy).
            connectivity.registerDefaultNetworkCallback(networkCallback)
        }

        net.post(sendLoop)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int = START_STICKY

    override fun onDestroy() {
        sensorManager.unregisterListener(this)
        runCatching { connectivity.unregisterNetworkCallback(networkCallback) }
        net.removeCallbacksAndMessages(null)
        net.post { udp?.close(); udp = null }
        netThread.quitSafely()
        tcpHandler.removeCallbacksAndMessages(null)
        tcpHandler.post { closeTcp() }
        tcpThread.quitSafely()
        if (wakeLock.isHeld) wakeLock.release()
        update { State(running = false) }
        super.onDestroy()
    }

    override fun onSensorChanged(event: SensorEvent) {
        bpm = event.values[0].toInt()
        accuracy = event.accuracy
        lastSensorAt = SystemClock.elapsedRealtime()
        update { it.copy(bpm = bpm, accuracy = accuracy) }
    }

    override fun onAccuracyChanged(sensor: Sensor?, acc: Int) {
        accuracy = acc
    }

    /** netThread */
    private fun useNetwork(n: Network, label: String) {
        udp?.close()
        udp = null
        if (via == "wifi") {
            udp = try {
                DatagramSocket().also { n.bindSocket(it) }
            } catch (e: Exception) {
                update { it.copy(error = "UDP: ${e.message}") }
                null
            }
        }
        network = n
        target = null
        tcpHandler.post { closeTcp(); tcpNextTry = 0 }
        update { it.copy(net = label, error = null) }
    }

    /** netThread: send one value per second, via UDP or TCP depending on the transport. */
    private fun send() {
        val n = network ?: return
        val host = Prefs.host(this)
        if (host.isBlank()) {
            update { it.copy(error = "Keine PC-IP eingetragen") }
            return
        }
        val port = Prefs.port(this)
        val age = if (lastSensorAt == 0L) -1.0
        else (SystemClock.elapsedRealtime() - lastSensorAt) / 1000.0
        val json = """{"bpm":$bpm,"acc":$accuracy,"seq":${seq++},"age":$age,"via":"$via"}"""

        if (via == "phone") {
            tcpHandler.post { sendTcp(n, host, port, json) }
            return
        }
        try {
            if (host != targetHost || target == null) {
                target = n.getByName(host)
                targetHost = host
            }
            val s = udp ?: return
            val bytes = json.toByteArray()
            s.send(DatagramPacket(bytes, bytes.size, target, port))
            update { it.copy(sent = it.sent + 1, error = null) }
        } catch (e: Exception) {
            target = null
            update { it.copy(error = "UDP: ${e.message ?: e.javaClass.simpleName}") }
        }
    }

    /** tcpThread: keeps one connection open and reconnects every 5 s after a failure. */
    private fun sendTcp(n: Network, host: String, port: Int, json: String) {
        if (tcp == null) {
            val now = SystemClock.elapsedRealtime()
            if (now < tcpNextTry) return
            tcpNextTry = now + TCP_RETRY_MS
            try {
                val s = n.socketFactory.createSocket()
                s.tcpNoDelay = true
                s.connect(InetSocketAddress(n.getByName(host), port), 3000)
                tcp = s
                tcpOut = s.getOutputStream()
                update { it.copy(tcp = true, error = null) }
            } catch (e: Exception) {
                closeTcp()
                update { it.copy(error = "TCP: ${e.message ?: e.javaClass.simpleName}") }
                return
            }
        }
        try {
            tcpOut?.write((json + "\n").toByteArray())
            tcpOut?.flush()
            update { it.copy(sent = it.sent + 1, error = null) }
        } catch (e: Exception) {
            closeTcp()
            update { it.copy(error = "TCP: ${e.message ?: e.javaClass.simpleName}") }
        }
    }

    /** tcpThread */
    private fun closeTcp() {
        runCatching { tcp?.close() }
        tcp = null
        tcpOut = null
        if (state.tcp) update { it.copy(tcp = false) }
    }

    private fun buildNotification(): Notification {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(
            NotificationChannel(CHANNEL, "Pulsmessung", NotificationManager.IMPORTANCE_LOW)
        )
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        val way = if (via == "wifi") "WLAN" else "Handy"
        return Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_heart)
            .setContentTitle("HR Bridge")
            .setContentText("Sendet Puls an ${Prefs.target(this)} ($way)")
            .setContentIntent(open)
            .setOngoing(true)
            .setCategory(Notification.CATEGORY_WORKOUT)
            .build()
    }
}
