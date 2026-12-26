package app.knut

import android.media.*
import android.util.Log
import okhttp3.*
import okhttp3.RequestBody.Companion.asRequestBody
import okio.ByteString
import okio.ByteString.Companion.toByteString
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

/** The computer that Claude runs on. */
class Home(val host: String, val port: Int, val key: String, val pin: String)

/** The encrypted connection to Knut's server on the computer. It accepts one certificate only: the paired one. */
class Link {
    @Volatile private var ws: WebSocket? = null
    @Volatile var open = false; private set
    private var started = false
    private lateinit var client: OkHttpClient

    @Synchronized fun start() { if (!started) { started = true; connect() } }
    @Synchronized fun restart() { started = true; open = false; ws?.cancel(); ws = null; connect() }

    private fun computer(): Home? = Desk.prefs.run { getString("key", "")!!.ifEmpty { null }?.let { Home(getString("host", "")!!, getInt("port", 10443), it, getString("pin", "")!!) } }

    private fun build(home: Home): OkHttpClient {
        val pin = home.pin
        val trust = object : X509TrustManager {
            override fun checkClientTrusted(c: Array<X509Certificate>, a: String) = throw CertificateException()
            override fun checkServerTrusted(c: Array<X509Certificate>, a: String) {
                val got = MessageDigest.getInstance("SHA-256").digest(c[0].encoded).joinToString("") { "%02x".format(it) }
                if (pin.length != 64 || got != pin) throw CertificateException("not the paired computer")
            }
            override fun getAcceptedIssuers() = arrayOf<X509Certificate>()
        }
        val tls = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), null) }
        return OkHttpClient.Builder().sslSocketFactory(tls.socketFactory, trust).hostnameVerifier { _, _ -> true } // the certificate itself is checked above
            .pingInterval(20, TimeUnit.SECONDS).connectTimeout(4, TimeUnit.SECONDS).writeTimeout(5, TimeUnit.MINUTES).build()
    }

    private fun request(h: Home, path: String) = Request.Builder().url("https://${h.host}:${h.port}$path").header("Authorization", "Bearer " + h.key)

    private fun later() { Desk.main.postDelayed({ if (ws == null) connect() }, 4000) }

    private fun connect() {
        val h = computer() ?: return later() // not paired yet
        client = build(h)
        ws = client.newWebSocket(request(h, "/ws" + Desk.screenQuery).build(), object : WebSocketListener() {
            override fun onOpen(w: WebSocket, r: Response) { if (w === ws) { open = true; Log.i(TAG, "connected to the computer"); Desk.js("linkState(true)"); Thread { flush() }.start() } }
            override fun onMessage(w: WebSocket, text: String) { runCatching { message(text) }.onFailure { logged("message", it) } }
            override fun onMessage(w: WebSocket, bytes: ByteString) = Desk.voice.play(bytes.toByteArray())
            override fun onClosing(w: WebSocket, code: Int, reason: String) { w.close(1000, null); lost(w) }
            override fun onFailure(w: WebSocket, t: Throwable, r: Response?) { logged("connection", t); lost(w) }
        })
    }

    private fun lost(w: WebSocket) {
        if (w !== ws) return
        ws = null; open = false
        Desk.ears.streaming = false
        Desk.voice.stop("connection")
        Desk.js("linkState(false)")
        later()
    }

    /** Sends a kept file to the computer, now or as soon as it is on. */
    fun toComputer(name: String): String {
        val f = Device.existing(name)
        val c = computer() ?: error("No computer is paired.")
        try { return "Sent to the computer as " + upload(c, f) }
        catch (e: java.io.IOException) {
            logged("upload", e)
            val p = Desk.prefs; p.edit().putStringSet("outbox", p.getStringSet("outbox", setOf())!! + name).commit()
            return "The computer is off or not reachable. The file will be sent when it is on."
        }
    }

    private fun upload(c: Home, f: File): String {
        val url = "/upload?name=" + java.net.URLEncoder.encode(f.name, "UTF-8")
        build(c).newBuilder().readTimeout(5, TimeUnit.MINUTES).build().newCall(request(c, url).post(f.asRequestBody()).build()).execute().use {
            if (!it.isSuccessful) error("The computer did not take the file (${it.code}).")
            return JSONObject(it.body.string()).getString("name")
        }
    }

    private fun flush() {
        val c = computer() ?: return
        for (n in Desk.prefs.getStringSet("outbox", setOf())!!.toList()) runCatching { Device.file(n).takeIf { it.isFile }?.let { upload(c, it) } }
            .onSuccess { val p = Desk.prefs; p.edit().putStringSet("outbox", p.getStringSet("outbox", setOf())!! - n).commit() }.onFailure { logged("outbox", it) }
    }

    private fun message(text: String) {
        val m = JSONObject(text)
        when (m.getString("t")) {
            "audio" -> { Desk.hold(true); Desk.voice.rate(m.getInt("rate")) }
            "heard" -> { Desk.hold(true); Desk.js("linkMessage($text)") }
            "said", "done" -> Desk.voice.then { if (m.getString("t") == "done" && !m.optBoolean("listen")) Desk.hold(false); Desk.js("linkMessage($text)") } // in step with the voice
            "welcome" -> Desk.js("linkMessage($text)")
            "hush" -> { Desk.voice.stop("new"); Desk.js("linkMessage($text)") }
            "ready" -> if (Desk.ears.streaming) { Tone.play(); Desk.js("linkMessage($text)") } // only the name so far: the microphone stays open
            "stopping" -> Desk.ears.stopping(m.optBoolean("yes"))
            "woke" -> if (Desk.ears.streaming) Desk.ears.called()
            "listened" -> { Desk.ears.streaming = false; Desk.duck(false); Desk.js("linkMessage($text)") }
            "fetch" -> Thread {
                val r = runCatching { download(client, request(computer()!!, m.getString("path")).build(), m.getString("name")) }
                send(JSONObject().put("t", "result").put("id", m.getString("id")).put("ok", r.isSuccess).put("text", r.getOrElse { it.message ?: "failed" }).toString())
            }.start()
            "update" -> Thread {
                val r = runCatching { val f = Device.file(download(client, request(computer()!!, m.getString("path")).build(), "update.apk")); try { Updater.install(f) } finally { f.delete() } }
                    .onFailure { logged("update", it) }
                send(JSONObject().put("t", "result").put("id", m.getString("id")).put("ok", r.isSuccess).put("text", if (r.isSuccess) "The phone asks now: tap Update." else r.exceptionOrNull()?.message ?: "failed").toString())
            }.start()
            else -> Desk.js("linkMessage($text)")
        }
    }

    fun send(json: String) = ws?.send(json) ?: false
    fun send(pcm: ByteArray) { ws?.send(pcm.toByteString()) }

    companion object {
        private val web = OkHttpClient.Builder().callTimeout(30, TimeUnit.MINUTES).build()
        fun fetch(url: String, name: String) = download(web, Request.Builder().url(url).build(), name)

        private fun download(c: OkHttpClient, r: Request, name: String): String {
            val target = Device.free(name)
            val part = File(target.parentFile, ".part-" + System.nanoTime())
            try {
                c.newCall(r).execute().use { a ->
                    if (!a.isSuccessful) error("the server answered ${a.code}")
                    val b = a.body
                    if (b.contentLength() > Device.space() - 2_000_000_000) error("not enough free space")
                    b.byteStream().use { i -> part.outputStream().use { o -> i.copyTo(o, 1 shl 18) } }
                }
                if (!part.renameTo(target)) error("could not save")
                return target.name
            } finally { part.delete() }
        }
    }
}

/** Plays what Claude says, and keeps captions in step with it. */
class Voice {
    private sealed interface Item
    private class Sound(val pcm: ByteArray) : Item
    private class Rate(val hz: Int) : Item
    private class Then(val run: () -> Unit) : Item

    private val queue = LinkedBlockingQueue<Item>()
    @Volatile private var written = 0
    private val came = java.util.concurrent.atomic.AtomicInteger() // of what is being said now
    private var from = 0
    @Volatile private var round = 0 // goes up when it is told to stop
    @Volatile private var track: AudioTrack? = null
    @Volatile var speaking = false; private set

    init { Thread({ while (true) runCatching { step(queue.take()) }.onFailure { logged("voice", it) } }, "voice").start() }

    private fun step(i: Item) {
        when (i) {
            is Rate -> if (track?.sampleRate != i.hz) {
                track?.let { runCatching { rest(it) }; it.release() }; written = 0; from = 0
                val f = AudioFormat.Builder().setSampleRate(i.hz).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build()
                track = AudioTrack.Builder().setAudioFormat(f).setBufferSizeInBytes(maxOf(i.hz, AudioTrack.getMinBufferSize(i.hz, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)))
                    .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()).build()
            }
            is Sound -> track?.let { val r = round; measure(i.pcm, it.sampleRate); speaking = true; if (it.playState != AudioTrack.PLAYSTATE_PLAYING) it.play(); val n = it.write(i.pcm, 0, i.pcm.size); if (r == round && n > 0) written += n / 2 }
            // The last words are still in the speaker when the queue is empty. "done" lets the microphone take over, so it waits for them.
            is Then -> { if (queue.isEmpty() && speaking) { track?.let { rest(it) }; if (queue.isEmpty()) quiet("") }; i.run() }
        }
    }

    // How loud what comes out of the speaker is, ten times a second, so that the mascot's mouth moves with it.
    private val loud = java.util.concurrent.ConcurrentLinkedQueue<Pair<Int, Float>>()
    private var showing = false

    private fun measure(pcm: ByteArray, hz: Int) {
        val part = hz / 10 * 2
        for (at in pcm.indices step part) loud.add(written + at / 2 to rms(pcm, at, minOf(pcm.size, at + part)) / 7000f)
        if (!showing) { showing = true; Desk.main.post(show) }
    }

    private val show = object : Runnable {
        override fun run() {
            val head = track?.playbackHeadPosition ?: 0
            var now: Float? = null
            while (loud.peek()?.let { it.first <= head } == true) now = loud.poll()?.second
            if (!speaking) { loud.clear(); showing = false; Desk.loud(0f); return }
            now?.let { Desk.loud(it) }
            Desk.main.postDelayed(this, 100)
        }
    }

    private fun rest(t: AudioTrack) {
        val end = System.currentTimeMillis() + 2500
        while (speaking && t.playbackHeadPosition < written && System.currentTimeMillis() < end) Thread.sleep(50)
        if (speaking) Thread.sleep(150)
    }

    fun rate(hz: Int) { queue.put(Rate(hz)) }
    fun play(pcm: ByteArray) { came.addAndGet(pcm.size / 2); queue.put(Sound(pcm)) }
    fun then(run: () -> Unit) { queue.put(Then(run)) }
    fun stop(why: String = "tap") { round++; queue.clear(); quiet(why); runCatching { track?.pause(); track?.flush(); written = 0; from = 0 }; came.set(0) }

    /** Tells the server how much of what it sent was really heard: the only way to see that an answer was cut off. */
    @Synchronized private fun quiet(why: String) {
        if (!speaking) return
        speaking = false
        val t = track ?: return
        val heard = (minOf(t.playbackHeadPosition, written) - from).coerceAtLeast(0); val all = came.get()
        came.addAndGet(-(written - from)); from = written
        val hz = t.sampleRate.toDouble()
        Desk.link.send(JSONObject().put("t", "played").put("sec", heard / hz).put("of", all / hz).put("why", why).toString())
    }
}

/** Says that Knut waits for your words: two short soft notes. As loud in the room at every volume setting, softer at night. */
object Tone {
    private const val HZ = 44100
    var level: Int get() = Desk.prefs.getInt("tone", 1); set(v) { Desk.prefs.edit().putInt("tone", v.coerceIn(0, 3)).apply() }
    private val pcm by lazy {
        ShortArray((HZ * .15).toInt()) { i ->
            val t = i.toDouble() / HZ; val second = t >= .06; val s = if (second) t - .06 else t; val long = if (second) .09 else .06
            (32000 * minOf(1.0, s * 150) * Math.exp(-s * 28) * minOf(1.0, (long - s) * 150) * Math.sin(2 * Math.PI * (if (second) 880.0 else 660.0) * s)).toInt().toShort()
        }
    }

    /** How much quieter than full scale, in decibels, so that the volume setting hardly changes it. */
    fun db(level: Int, volumeDb: Float, hour: Int): Float = ((-38f + 8f * level) - (if (hour >= 22 || hour < 7) 6f else 0f) - volumeDb).coerceIn(-45f, -8f)

    fun play() {
        val now = level
        if (now == 0 || Desk.voice.speaking) return
        val am = Desk.app.getSystemService(AudioManager::class.java)
        val volume = am.getStreamVolumeDb(AudioManager.STREAM_MUSIC, am.getStreamVolume(AudioManager.STREAM_MUSIC), android.media.AudioDeviceInfo.TYPE_BUILTIN_SPEAKER)
        if (!volume.isFinite()) return // the sound is off
        val f = AudioFormat.Builder().setSampleRate(HZ).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build()
        val t = AudioTrack.Builder().setAudioFormat(f).setTransferMode(AudioTrack.MODE_STATIC).setBufferSizeInBytes(pcm.size * 2)
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()).build()
        t.write(pcm, 0, pcm.size); t.setVolume(Math.pow(10.0, db(now, volume, java.time.LocalTime.now().hour) / 20.0).toFloat()); t.play()
        Desk.main.postDelayed({ t.release() }, 600)
    }
}

/** The sound for something new. */
object Chime {
    private const val HZ = 44100
    private val pcm by lazy {
        val notes = listOf(0.0 to 659.3, 0.16 to 987.8, 0.32 to 1318.5)
        ShortArray((HZ * 1.1).toInt()) { i ->
            val t = i.toDouble() / HZ
            val v = notes.filter { t >= it.first }.sumOf { (at, f) -> val s = t - at; Math.exp(-s * 6) * minOf(1.0, s * 300) * (Math.sin(2 * Math.PI * f * s) + .3 * Math.sin(4 * Math.PI * f * s)) }
            (v * 8500).toInt().coerceIn(-32767, 32767).toShort()
        }
    }

    fun ring() {
        Desk.duck(true)
        val f = AudioFormat.Builder().setSampleRate(HZ).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build()
        val t = AudioTrack.Builder().setAudioFormat(f).setTransferMode(AudioTrack.MODE_STATIC).setBufferSizeInBytes(pcm.size * 2)
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()).build()
        t.write(pcm, 0, pcm.size); t.play()
        Desk.main.postDelayed({ t.release(); if (!Desk.ears.streaming) Desk.duck(false) }, 1400)
    }
}

/** A new version of this app, sent by the computer. Android shows its own question, and takes only apps signed with the same key. */
object Updater {
    fun install(f: File) {
        val p = Desk.app.packageManager.packageInstaller
        val id = p.createSession(android.content.pm.PackageInstaller.SessionParams(android.content.pm.PackageInstaller.SessionParams.MODE_FULL_INSTALL).apply { setAppPackageName(Desk.app.packageName) })
        p.openSession(id).use { s ->
            s.openWrite("app", 0, f.length()).use { o -> f.inputStream().use { it.copyTo(o) }; s.fsync(o) }
            val back = android.app.PendingIntent.getBroadcast(Desk.app, id, android.content.Intent(Desk.app, Updated::class.java), android.app.PendingIntent.FLAG_UPDATE_CURRENT or (if (android.os.Build.VERSION.SDK_INT >= 31) android.app.PendingIntent.FLAG_MUTABLE else 0))
            s.commit(back.intentSender)
        }
    }
}

class Updated : android.content.BroadcastReceiver() {
    @Suppress("DEPRECATION")
    override fun onReceive(c: android.content.Context, i: android.content.Intent) {
        val s = i.getIntExtra(android.content.pm.PackageInstaller.EXTRA_STATUS, -99)
        if (s == android.content.pm.PackageInstaller.STATUS_PENDING_USER_ACTION) i.getParcelableExtra<android.content.Intent>(android.content.Intent.EXTRA_INTENT)?.let { c.startActivity(it.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)) }
        else Log.i(TAG, "update: $s ${i.getStringExtra(android.content.pm.PackageInstaller.EXTRA_STATUS_MESSAGE)}")
    }
}
