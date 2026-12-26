package app.knut

import android.Manifest
import android.annotation.SuppressLint
import android.content.pm.PackageManager
import android.media.*
import android.media.audiofx.AcousticEchoCanceler
import android.util.Log
import org.json.JSONObject
import org.vosk.Model
import org.vosk.Recognizer
import java.io.File

/** How loud 16 bit sound is from one byte to another. */
fun rms(pcm: ByteArray, from: Int, to: Int): Float {
    var sum = 0.0; var n = 0
    for (i in from until to - 1 step 2) { val v = (pcm[i].toInt() and 255) or (pcm[i + 1].toInt() shl 8); sum += v.toDouble() * v; n++ }
    return if (n == 0) 0f else kotlin.math.sqrt(sum / n).toFloat()
}

/** Makes quiet speech as loud as normal speech for the recognition of the name: up to 16 times, by the loudest of the last seconds. */
class Lift {
    private var peak = 300f
    fun up(pcm: ByteArray): ByteArray {
        peak = maxOf(rms(pcm, 0, pcm.size) + 1, peak * .97f, 90f)
        val by = (2200f / peak).coerceIn(1f, 16f)
        if (by == 1f) return pcm
        val out = ByteArray(pcm.size)
        for (i in 0 until pcm.size - 1 step 2) {
            val v = (((pcm[i].toInt() and 255) or (pcm[i + 1].toInt() shl 8)) * by).toInt().coerceIn(-32000, 32000)
            out[i] = v.toByte(); out[i + 1] = (v shr 8).toByte()
        }
        return out
    }
}

/** Listens for "Hey Knut" or just "Knut" on the phone. Sound leaves the phone only after that, until you stop talking, and for a moment
 * after something new popped up, so that "read it" works. */
class Ears {
    private val LONGEST = 45_000 // the server ends after 30 seconds at the latest
    private val STEPS = 3 // tenths of a second the phrase has to stand: first guesses change quickly
    /** Whether the sound goes to the server. It says when to end; if that gets lost, the microphone closes by itself. */
    @Volatile var streaming = false
        set(on) { if (on && !field) since = android.os.SystemClock.elapsedRealtime(); field = on }
    @Volatile private var since = 0L
    @Volatile var muted = false
    private var started = false
    private val german by lazy { Model(unpack("model-de").path) } // knows the name Knut
    private val english by lazy { Model(unpack("model-en").path) } // tells "stop" from other words better
    private val rule by lazy { JSONObject(Desk.app.assets.open("wake.json").reader().readText()) }
    private val wake by lazy { Regex(rule.getString("wake")) }
    private val bare by lazy { Regex(rule.getString("bare")) } // only a guess: the server looks again before anything is interrupted
    private val stop by lazy { Regex(rule.getString("stop")) }

    @Synchronized fun start() {
        if (started || Desk.app.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) return
        started = true
        Thread({ while (true) { runCatching { listen() }.onFailure { logged("ears", it) }; Thread.sleep(3000) } }, "ears").start()
    }

    fun ask() { if (!muted) { Desk.voice.stop(); Desk.hold(true); streaming = true; Tone.play() } }
    /** After the sound for something new: other sound gets quieter, and what you say is listened to for a few seconds. */
    fun offer() { if (!muted && !streaming) { Desk.duck(true); streaming = true; Desk.main.postDelayed({ Desk.duck(false) }, 12_000) } }

    private fun waker() = Recognizer(german, 16000f, rule.getJSONArray("wakeWords").toString())
    private fun stopper() = Recognizer(english, 16000f, rule.getJSONArray("stopWords").toString())

    @SuppressLint("MissingPermission")
    private fun listen() {
        val mic = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, 16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, 32000)
        val echo = if (AcousticEchoCanceler.isAvailable()) AcousticEchoCanceler.create(mic.audioSessionId)?.apply { enabled = true } else null
        val rec = waker(); val ender = stopper(); val lift = Lift()
        try {
            mic.startRecording()
            Log.i(TAG, "listening")
            val buf = ByteArray(3200) // a tenth of a second
            var before = ByteArray(0)
            var sure = 0; var stops = 0; var wasBusy = false; var heard = false; var asked = 0L; var talked = 0L
            while (true) {
                val n = mic.read(buf, 0, buf.size)
                if (n <= 0) error("the microphone stopped ($n)")
                if (muted) { streaming = false; continue }
                if (streaming && android.os.SystemClock.elapsedRealtime() - since > LONGEST) {
                    Log.w(TAG, "nobody ended the listening"); streaming = false; Desk.link.send("{\"t\":\"stop\"}"); Desk.main.post { Desk.hold(false); Desk.duck(false); Desk.js("halt()") }
                }
                if (streaming) {
                    // from a quiet room to a loud voice, as the ear hears it; only this number goes to the page
                    Desk.loud(((20 * kotlin.math.log10(rms(buf, 0, n) + 1) - 42) / 30).coerceIn(0f, 1f)); heard = true
                    Desk.link.send(buf.copyOf(n)); continue
                }
                if (heard) { heard = false; Desk.loud(0f) }
                val pcm = buf.copyOf(n)
                if (Desk.voice.speaking) talked = System.currentTimeMillis()
                val talking = System.currentTimeMillis() - talked < 1000 // the room still answers for a moment
                val text = hear(rec, lift.up(pcm))
                val hey = wake.containsMatchIn(text)
                sure = if (hey || bare.containsMatchIn(text)) sure + 1 else 0
                // Only while Claude is at it, so a video that says "stop" changes nothing.
                val busy = Desk.busy || talking
                if (busy != wasBusy) { wasBusy = busy; ender.reset() }
                stops = if (busy && stop.containsMatchIn(hear(ender, pcm))) stops + 1 else 0
                val need = if (talking) STEPS + 1 else STEPS
                if (stops >= (if (talking) STEPS + 2 else STEPS) && sure == 0) {
                    stops = 0; rec.reset(); ender.reset()
                    // Claude's own voice can sound like "stop". The server knows what it sent and tells the two apart in about half a
                    // second. If it does not answer, "stop" counts: rather quiet than deaf.
                    if (!talking || !Desk.link.open) halted()
                    else if (System.currentTimeMillis() - asked > 4000) {
                        asked = System.currentTimeMillis(); Log.i(TAG, "maybe stop"); waits = true
                        Desk.link.send("{\"t\":\"stopped\"}"); Desk.link.send(before + pcm)
                        Desk.main.postDelayed({ if (waits) halted() }, 3500)
                    }
                }
                if (sure >= need) {
                    sure = 0; Log.i(TAG, if (hey) "heard the name" else "maybe the name")
                    rec.reset()
                    if (!Desk.link.open) continue
                    if (hey && !busy) called()
                    // "Knut" alone shows nothing until the server agrees, a quarter of a second later: a window that opens and closes
                    // at once is worse.
                    // While Claude talks or thinks, "Hey Knut" is looked at first too, so that its own voice does not end an answer.
                    Desk.link.send("{\"t\":\"listen\",\"wake\":true,\"bare\":${!hey || busy},\"hey\":$hey,\"talking\":$talking}")
                    Desk.link.send(before + pcm)
                    streaming = true
                }
                before = (before + pcm).let { it.copyOfRange(maxOf(0, it.size - 64000), it.size) } // two seconds: the server checks the name again
            }
        } finally { rec.close(); ender.close(); echo?.release(); mic.release() }
    }

    @Volatile private var waits = false // for the server's word on a "stop"
    fun stopping(yes: Boolean) { if (waits) { waits = false; if (yes) halted() } }
    private fun halted() { waits = false; Desk.voice.stop("stop"); Desk.hold(false); Desk.js("halt()"); Log.i(TAG, "stopped by voice") }

    /** It was the name: whatever plays or talks makes way. */
    fun called() {
        Desk.voice.stop("name")
        Desk.hold(true)
        if (Hands.it == null) Desk.toFront() // else captions appear over the app in front
        Desk.js("woke()")
    }

    private fun hear(rec: Recognizer, pcm: ByteArray): String =
        if (rec.acceptWaveForm(pcm, pcm.size)) JSONObject(rec.result).optString("text") else JSONObject(rec.partialResult).optString("partial")

    /** For tests: does a kept 16 kHz recording wake it? */
    fun hears(name: String): String = waker().use { r ->
        val pcm = Device.file(name).readBytes().drop(44).toByteArray()
        var sure = 0; val lift = Lift()
        for (part in pcm.asSequence().chunked(3200)) {
            val t = hear(r, lift.up(part.toByteArray()))
            val hey = wake.containsMatchIn(t)
            sure = if (hey || bare.containsMatchIn(t)) sure + 1 else 0
            if (sure >= STEPS) return@use if (hey) "hey" else "maybe"
        }
        "no"
    }

    private fun unpack(name: String): File {
        val dir = File(Desk.app.filesDir, name)
        val done = File(dir, ".done")
        if (!done.exists()) { dir.deleteRecursively(); copy(name, dir); done.createNewFile() }
        return dir
    }

    private fun copy(path: String, to: File) {
        val kids = Desk.app.assets.list(path)!!
        if (kids.isEmpty()) Desk.app.assets.open(path).use { i -> to.outputStream().use { i.copyTo(it) } }
        else { to.mkdirs(); for (k in kids) copy("$path/$k", File(to, k)) }
    }
}
