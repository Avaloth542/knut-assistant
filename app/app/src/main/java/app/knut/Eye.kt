package app.knut

import android.annotation.SuppressLint
import android.graphics.BitmapFactory
import android.graphics.ImageFormat
import android.hardware.camera2.*
import android.hardware.camera2.params.OutputConfiguration
import android.hardware.camera2.params.SessionConfiguration
import android.media.Image
import android.media.ImageReader
import android.os.Handler
import android.os.HandlerThread
import android.util.Log
import org.tensorflow.lite.Interpreter
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit

/** Is somebody in the room? The front camera looks for two seconds, a small model on the phone itself searches for a person, and the
 * pictures are gone again: they are never written to a file and never leave this class. Only "present", "away" or "unknown" does.
 * Off until it is switched on by a tap, and it looks only when it is asked. */
object Eye {
    private const val SIDE = 320
    private const val DARK = 28 // of 255, on average: nobody can be told from a dark room
    private const val SURE = 0.5f; private const val MAYBE = 0.3f
    var on: Boolean
        get() = Desk.prefs.getBoolean("eye", false)
        set(v) { Desk.prefs.edit().putBoolean("eye", v).apply() }

    private val model by lazy {
        val b = Desk.app.assets.open("person.tflite").readBytes()
        Interpreter(ByteBuffer.allocateDirect(b.size).order(ByteOrder.nativeOrder()).put(b), Interpreter.Options().setNumThreads(2))
    }

    @Synchronized fun look(): String {
        if (!on) return "unknown"
        return runCatching { camera() }.onFailure { logged("eye", it) }.getOrDefault("unknown").also { Log.i(TAG, "eye: $it") }
    }

    /** What a few pictures say together. One sure sight is enough; "away" needs light and no hint of anybody in any of them. */
    private fun word(seen: List<Float?>) = when {
        seen.any { it != null && it >= SURE } -> "present"
        seen.size < 3 || seen.any { it == null || it >= MAYBE } -> "unknown"
        else -> "away"
    }

    /** How sure the model is that there is a person, or null in the dark. */
    private fun person(rgb: ByteBuffer): Float? {
        var sum = 0L; var n = 0
        for (i in 0 until rgb.capacity() step 3) {
            val r = rgb.get(i).toInt() and 255; val g = rgb.get(i + 1).toInt() and 255; val b = rgb.get(i + 2).toInt() and 255
            if (r != 128 || g != 128 || b != 128) { sum += r + g + b; n += 3 } // not the grey beside the picture
        }
        if (n == 0 || sum / n < DARK) return null
        val out = HashMap<Int, Any>(); var scores = arrayOf(FloatArray(0)); var classes = arrayOf(FloatArray(0))
        for (i in 0 until model.outputTensorCount) {
            val s = model.getOutputTensor(i).shape()
            out[i] = when { s.size == 3 -> Array(s[0]) { Array(s[1]) { FloatArray(s[2]) } }; s.size == 1 -> FloatArray(s[0]); else -> Array(s[0]) { FloatArray(s[1]) } }
        }
        rgb.rewind()
        model.runForMultipleInputsOutputs(arrayOf(rgb), out)
        // Of the two lists, the scores are the one that never goes up.
        for (o in out.values) if (o is Array<*> && o[0] is FloatArray) {
            @Suppress("UNCHECKED_CAST") val a = o as Array<FloatArray>
            if (a[0].all { it in 0f..1f } && a[0].asList().zipWithNext().all { (x, y) -> x >= y } && a[0].any { it % 1f != 0f }) scores = a else classes = a
        }
        return scores[0].indices.filter { classes[0].getOrElse(it) { 1f }.toInt() == 0 }.maxOfOrNull { scores[0][it] } ?: 0f
    }

    private fun picture() = ByteBuffer.allocateDirect(SIDE * SIDE * 3).order(ByteOrder.nativeOrder())

    /** The camera's picture, upright, filling a square; what is left of the square stays grey. */
    private fun square(w: Int, h: Int, turn: Int, pixel: (Int, Int) -> Int): ByteBuffer {
        val out = picture(); val uw = if (turn % 180 == 0) w else h; val uh = if (turn % 180 == 0) h else w
        val k = maxOf(uw, uh).toFloat() / SIDE
        for (y in 0 until SIDE) for (x in 0 until SIDE) {
            val u = (x * k).toInt(); val v = (y * k).toInt()
            val c = if (u >= uw || v >= uh) 0x808080 else when (turn) { 90 -> pixel(v, h - 1 - u); 180 -> pixel(w - 1 - u, h - 1 - v); 270 -> pixel(w - 1 - v, u); else -> pixel(u, v) }
            out.put((c shr 16).toByte()).put((c shr 8).toByte()).put(c.toByte())
        }
        return out
    }

    private fun of(i: Image, turn: Int): ByteBuffer {
        val (py, pu, pv) = i.planes; val a = py.buffer; val b = pu.buffer; val c = pv.buffer
        return square(i.width, i.height, turn) { x, y ->
            val l = a.get(y * py.rowStride + x * py.pixelStride).toInt() and 255; val o = y / 2 * pu.rowStride + x / 2 * pu.pixelStride
            val u = (b.get(o).toInt() and 255) - 128; val v = (c.get(o).toInt() and 255) - 128
            fun f(x: Double) = x.toInt().coerceIn(0, 255)
            (f(l + 1.402 * v) shl 16) or (f(l - .344 * u - .714 * v) shl 8) or f(l + 1.772 * u)
        }
    }

    @SuppressLint("MissingPermission")
    private fun camera(): String {
        val cm = Desk.app.getSystemService(CameraManager::class.java)
        val id = cm.cameraIdList.firstOrNull { cm.getCameraCharacteristics(it)[CameraCharacteristics.LENS_FACING] == CameraMetadata.LENS_FACING_FRONT } ?: return "unknown"
        val turn = ((cm.getCameraCharacteristics(id)[CameraCharacteristics.SENSOR_ORIENTATION] ?: 0) + (Desk.screen?.display?.rotation ?: 1) * 90) % 360
        val thread = HandlerThread("eye").apply { start() }; val h = Handler(thread.looper)
        val reader = ImageReader.newInstance(640, 480, ImageFormat.YUV_420_888, 2)
        val pictures = LinkedBlockingQueue<Any>(); var camera: CameraDevice? = null; val began = System.currentTimeMillis(); var last = 0L
        try {
            reader.setOnImageAvailableListener({ r -> r.acquireLatestImage()?.use { i ->
                val now = System.currentTimeMillis() // the first second goes to finding the right light
                if (now - began > 1200 && now - last > 350 && pictures.isEmpty()) { last = now; pictures.put(of(i, turn)) }
            } }, h)
            cm.openCamera(id, object : CameraDevice.StateCallback() {
                override fun onDisconnected(c: CameraDevice) { pictures.put("in use") }
                override fun onError(c: CameraDevice, e: Int) { pictures.put("error $e") }
                override fun onOpened(c: CameraDevice) {
                    camera = c
                    c.createCaptureSession(SessionConfiguration(SessionConfiguration.SESSION_REGULAR, listOf(OutputConfiguration(reader.surface)), { h.post(it) }, object : CameraCaptureSession.StateCallback() {
                        override fun onConfigureFailed(s: CameraCaptureSession) { pictures.put("not configured") }
                        override fun onConfigured(s: CameraCaptureSession) { s.setRepeatingRequest(c.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW).apply { addTarget(reader.surface) }.build(), null, h) }
                    }))
                }
            }, h)
            val seen = mutableListOf<Float?>()
            while (seen.size < 5) {
                val p = pictures.poll(5, TimeUnit.SECONDS) as? ByteBuffer ?: return "unknown"
                seen += person(p)
                if (word(seen) == "present") break
            }
            return word(seen)
        } finally { camera?.close(); reader.close(); thread.quitSafely() }
    }

    /** For tests: the same with a kept picture. */
    fun sees(name: String): String {
        val b = BitmapFactory.decodeFile(Device.existing(name).path) ?: return "no picture"
        val began = System.currentTimeMillis(); val p = person(square(b.width, b.height, 0) { x, y -> b.getPixel(x, y) })
        return "${word(listOf(p, p, p))} $p ${System.currentTimeMillis() - began} ms"
    }
}
