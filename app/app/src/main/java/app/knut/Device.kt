package app.knut

import android.annotation.SuppressLint
import android.content.*
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageFormat
import android.hardware.camera2.*
import android.hardware.camera2.params.OutputConfiguration
import android.hardware.camera2.params.SessionConfiguration
import android.media.AudioManager
import android.media.ExifInterface
import android.media.ImageReader
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.*
import android.provider.CalendarContract
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.TimeZone
import java.util.concurrent.Executors
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit

/** The phone's functions, called by the page. */
object Device {
    private val pool = Executors.newCachedThreadPool()
    private val store get() = File(Desk.app.filesDir, "files").apply { mkdirs() }

    fun space() = StatFs(Desk.app.filesDir.path).availableBytes

    fun file(name: String): File {
        require(name.isNotBlank() && name.length < 150 && !name.startsWith(".") && name.none { it in "/\\:*?\"<>|" || it < ' ' }) { "This file name does not work." }
        return File(store, name)
    }

    fun existing(name: String) = file(name).also { if (!it.isFile) error("There is no such file.") }

    /** A file under this name, or with a number when it is taken: nothing is overwritten. */
    fun free(name: String): File {
        val clean = name.map { if (it in "/\\:*?\"<>|" || it < ' ') '-' else it }.joinToString("").trimStart('.').takeLast(120).ifBlank { "file" }
        val base = clean.substringBeforeLast('.', clean); val end = clean.removePrefix(base)
        return generateSequence(1) { it + 1 }.map { file(if (it == 1) clean else "$base ($it)$end") }.first { !it.exists() }
    }

    fun call(id: String, name: String, a: JSONObject, answer: (String) -> Unit) = pool.execute {
        val r = runCatching { run(name, a) }.onFailure { logged(name, it) }
        val v = r.getOrElse { it.message ?: "failed" }
        val json = when (v) { null, Unit -> "null"; is String -> JSONObject.quote(v); else -> v.toString() }
        answer("nativeDone(${JSONObject.quote(id)},${r.isSuccess},$json)")
    }

    private fun run(name: String, a: JSONObject): Any? = when (name) {
        "status" -> status()
        "load" -> File(Desk.app.filesDir, "state.json").takeIf { it.exists() }?.let { JSONObject(it.readText()) }
        "save" -> synchronized(this) {
            val t = File(Desk.app.filesDir, "state.tmp"); t.writeText(a.getJSONObject("state").toString()); t.renameTo(File(Desk.app.filesDir, "state.json")); null
        }
        "files" -> JSONArray(store.listFiles()!!.filter { it.isFile && !it.name.startsWith(".") }.sortedByDescending { it.lastModified() }
            .map { JSONObject().put("name", it.name).put("size", it.length()).put("at", it.lastModified()) })
        "readText" -> existing(a.getString("name")).let { if (it.length() > 2_000_000) error("This file is too long to read."); it.readText() }
        "writeText" -> free(a.getString("name")).let { it.writeText(a.getString("text")); it.name }
        "readImage" -> small(existing(a.getString("name")))
        "remove" -> if (existing(a.getString("name")).delete()) null else error("could not delete")
        "download" -> a.getString("url").let { require(it.startsWith("https://")) { "Only https links can be saved." }; Link.fetch(it, a.getString("name")) }
        "openFile" -> error("This kind of file cannot be shown here.")
        "photo" -> photo(a.getString("camera") == "front").let { f ->
            val image = small(f); val keep = a.optString("name")
            if (keep.isEmpty()) f.delete() else f.renameTo(free(if (keep.endsWith(".jpg")) keep else "$keep.jpg"))
            image
        }
        "eye" -> { if (a.has("on")) Eye.on = a.getBoolean("on"); Eye.on }
        "someone" -> Eye.look()
        "volume" -> Desk.app.getSystemService(AudioManager::class.java).let {
            val p = a.getDouble("percent").coerceIn(0.0, 100.0)
            for (s in intArrayOf(AudioManager.STREAM_MUSIC, AudioManager.STREAM_ALARM)) it.setStreamVolume(s, Math.round(it.getStreamMaxVolume(s) * p / 100).toInt().coerceAtLeast(it.getStreamMinVolume(s)), 0)
        }
        "brightness" -> Desk.main.post { Desk.screen?.window?.let { w -> w.attributes = w.attributes.apply { screenBrightness = a.getDouble("percent").toFloat().let { p -> if (p < 0) -1f else (p / 100).coerceIn(0.01f, 1f) } } } }.let { null }
        "calendar" -> calendar(a.getLong("start"), a.getLong("end"))
        "calendarAdd" -> calendarAdd(a)
        "notifications" -> Notes.all(false)
        "openNote" -> Notes.open(a.getString("key"))
        "dismissNote" -> Notes.it?.cancelNotification(a.getString("key"))
        "apps" -> JSONArray(apps().keys.sorted())
        "openApp" -> openApp(a.getString("name"))
        "mute" -> { Desk.ears.muted = a.getBoolean("on"); null }
        "listen" -> Desk.ears.ask()
        "offer" -> Desk.ears.offer()
        "music" -> !Desk.voice.speaking && Desk.app.getSystemService(AudioManager::class.java).isMusicActive
        "tone" -> { if (a.has("level")) { Tone.level = a.getInt("level"); Tone.play() }; Tone.level }
        "chime" -> Chime.ring()
        "isFront" -> Desk.screen?.inFront == true
        "front" -> (Desk.screen?.inFront != true).also { Desk.toFront() }
        "busy" -> { Desk.busy = a.getBoolean("on"); null }
        "pauseMedia" -> Desk.pauseMedia().let { null }
        "back" -> { Hands.it?.other?.let { p -> Desk.app.packageManager.getLaunchIntentForPackage(p) }?.let { i -> Desk.main.post { Desk.app.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }; Thread.sleep(1500) }; null }
        "bubble" -> Hands.it?.say(a.getString("text")).let { null }
        "read" -> Hands.need().read()
        "tap" -> Hands.need().tap(a.getInt("element"), a.optBoolean("long"))
        "typeIn" -> Hands.need().type(a.getInt("element"), a.getString("text"), a.optBoolean("submit"))
        "scroll" -> Hands.need().scroll(a.getString("direction"))
        "key" -> Hands.need().key(a.getString("key"))
        "openLink" -> openLink(a.getString("url"))
        "map" -> openMap(a.getString("search"), a.optBoolean("directions"))
        "place" -> place()
        "toComputer" -> Desk.link.toComputer(a.getString("name"))
        "web" -> Desk.main.post { Desk.screen?.openWeb(a.getString("url")) }.let { null }
        "webClose" -> Desk.main.post { Desk.screen?.closeWeb() }.let { null }
        else -> error("unknown function")
    }

    private fun status(): JSONObject {
        val b = Desk.app.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))!!
        val n = Desk.app.getSystemService(ConnectivityManager::class.java).run { getNetworkCapabilities(activeNetwork) }
        return JSONObject().put("battery", b.getIntExtra(BatteryManager.EXTRA_LEVEL, 0) * 100 / b.getIntExtra(BatteryManager.EXTRA_SCALE, 100))
            .put("charging", b.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0).put("temperature", b.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) / 10.0)
            .put("freeGB", Math.round(space() / 1e8) / 10.0).put("model", Build.MODEL)
            .put("network", when { n == null -> "none"; n.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "Wi-Fi"; else -> "mobile or cable" })
            .put("microphone", if (Desk.ears.muted) "off" else "on").put("claudeOwnsPhone", Owner.isOwner(Desk.app))
    }

    private fun small(f: File): String {
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(f.path, o)
        o.inJustDecodeBounds = false; o.inSampleSize = maxOf(1, maxOf(o.outWidth, o.outHeight) / 1400)
        var b = BitmapFactory.decodeFile(f.path, o) ?: error("This is not a picture I can read.")
        val turn = when (ExifInterface(f.path).getAttributeInt(ExifInterface.TAG_ORIENTATION, 1)) {
            ExifInterface.ORIENTATION_ROTATE_90 -> 90; ExifInterface.ORIENTATION_ROTATE_180 -> 180; ExifInterface.ORIENTATION_ROTATE_270 -> 270; else -> 0
        }
        if (turn != 0) b = Bitmap.createBitmap(b, 0, 0, b.width, b.height, android.graphics.Matrix().apply { postRotate(turn.toFloat()) }, true)
        return ByteArrayOutputStream().also { b.compress(Bitmap.CompressFormat.JPEG, 82, it) }.toByteArray().let { Base64.encodeToString(it, Base64.NO_WRAP) }
    }

    @SuppressLint("MissingPermission")
    private fun photo(front: Boolean): File {
        val cm = Desk.app.getSystemService(CameraManager::class.java)
        val want = if (front) CameraMetadata.LENS_FACING_FRONT else CameraMetadata.LENS_FACING_BACK
        val id = cm.cameraIdList.firstOrNull { cm.getCameraCharacteristics(it)[CameraCharacteristics.LENS_FACING] == want } ?: error("There is no such camera.")
        val info = cm.getCameraCharacteristics(id)
        val size = info[CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP]!!.getOutputSizes(ImageFormat.JPEG).filter { it.width <= 2600 }.maxBy { it.width.toLong() * it.height }
        val sensor = info[CameraCharacteristics.SENSOR_ORIENTATION] ?: 0
        val screen = (Desk.screen?.display?.rotation ?: 1) * 90
        val turn = if (front) (sensor + screen) % 360 else (sensor - screen + 360) % 360
        val thread = HandlerThread("camera").apply { start() }
        val h = Handler(thread.looper)
        val reader = ImageReader.newInstance(size.width, size.height, ImageFormat.JPEG, 3)
        val texture = android.graphics.SurfaceTexture(false).apply { setDefaultBufferSize(640, 480) }
        val preview = android.view.Surface(texture)
        val done = LinkedBlockingQueue<Any>()
        var camera: CameraDevice? = null
        try {
            reader.setOnImageAvailableListener({ r -> r.acquireLatestImage()?.use { i -> ByteArray(i.planes[0].buffer.remaining()).also { i.planes[0].buffer.get(it); done.put(it) } } }, h)
            cm.openCamera(id, object : CameraDevice.StateCallback() {
                override fun onDisconnected(c: CameraDevice) { done.put("The camera is in use.") }
                override fun onError(c: CameraDevice, e: Int) { done.put("The camera did not start ($e).") }
                override fun onOpened(c: CameraDevice) {
                    camera = c
                    c.createCaptureSession(SessionConfiguration(SessionConfiguration.SESSION_REGULAR, listOf(OutputConfiguration(preview), OutputConfiguration(reader.surface)), { h.post(it) }, object : CameraCaptureSession.StateCallback() {
                        override fun onConfigureFailed(s: CameraCaptureSession) { done.put("The camera did not start.") }
                        override fun onConfigured(s: CameraCaptureSession) {
                            // A moment of preview, so that light and focus settle.
                            s.setRepeatingRequest(c.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW).apply { addTarget(preview) }.build(), null, h)
                            h.postDelayed({ runCatching { s.capture(c.createCaptureRequest(CameraDevice.TEMPLATE_STILL_CAPTURE).apply { addTarget(reader.surface); set(CaptureRequest.JPEG_ORIENTATION, turn) }.build(), null, h) }.onFailure { done.put("No picture.") } }, 900)
                        }
                    }))
                }
            }, h)
            return when (val r = done.poll(12, TimeUnit.SECONDS)) {
                is ByteArray -> File.createTempFile("photo", ".jpg", Desk.app.cacheDir).apply { writeBytes(r) }
                is String -> error(r)
                else -> error("The camera did not answer.")
            }
        } finally { camera?.close(); reader.close(); preview.release(); texture.release(); thread.quitSafely() }
    }

    private fun calendars(write: Boolean): List<Long> {
        val out = mutableListOf<Long>()
        val which = "${CalendarContract.Calendars.VISIBLE}=1 AND ${CalendarContract.Calendars.ACCOUNT_TYPE} NOT IN ('${CalendarContract.ACCOUNT_TYPE_LOCAL}','com.osp.app.signin')" + // nor Samsung's own, which is there on every Galaxy
            if (write) " AND ${CalendarContract.Calendars.CALENDAR_ACCESS_LEVEL}>=${CalendarContract.Calendars.CAL_ACCESS_CONTRIBUTOR}" else ""
        Desk.app.contentResolver.query(CalendarContract.Calendars.CONTENT_URI, arrayOf(CalendarContract.Calendars._ID), which, null, CalendarContract.Calendars.IS_PRIMARY + " DESC")?.use { while (it.moveToNext()) out += it.getLong(0) }
        return out
    }

    private fun calendar(start: Long, end: Long): JSONObject {
        val ids = runCatching { calendars(false) }.getOrDefault(emptyList())
        val list = JSONArray()
        if (ids.isNotEmpty()) {
            val uri = CalendarContract.Instances.CONTENT_URI.buildUpon().also { ContentUris.appendId(it, start); ContentUris.appendId(it, end) }.build()
            val cols = arrayOf("title", "begin", "end", "allDay", "eventLocation")
            Desk.app.contentResolver.query(uri, cols, "calendar_id IN (${ids.joinToString()})", null, "begin")?.use {
                while (it.moveToNext()) {
                    val day = it.getInt(3) == 1 // whole days are kept in UTC
                    val shift = { t: Long -> if (day) t - TimeZone.getDefault().getOffset(t) else t }
                    list.put(JSONObject().put("title", it.getString(0) ?: "").put("start", shift(it.getLong(1))).put("end", shift(it.getLong(2))).put("day", day).put("place", it.getString(4) ?: ""))
                }
            }
        }
        return JSONObject().put("allowed", ids.isNotEmpty()).put("events", list)
    }

    private fun calendarAdd(a: JSONObject): String {
        val id = calendars(true).firstOrNull() ?: error("There is no calendar on this phone. Use Google Calendar.")
        val v = ContentValues().apply {
            put(CalendarContract.Events.CALENDAR_ID, id); put(CalendarContract.Events.TITLE, a.getString("title")); put(CalendarContract.Events.DTSTART, a.getLong("start"))
            put(CalendarContract.Events.DTEND, a.getLong("end")); put(CalendarContract.Events.EVENT_LOCATION, a.optString("place")); put(CalendarContract.Events.EVENT_TIMEZONE, TimeZone.getDefault().id)
        }
        Desk.app.contentResolver.insert(CalendarContract.Events.CONTENT_URI, v) ?: error("could not add it")
        return "Added."
    }

    private fun apps() = Desk.app.packageManager.let { p -> p.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
        .filter { it.activityInfo.packageName != Desk.app.packageName }.associate { it.loadLabel(p).toString() to it.activityInfo.packageName } }

    private fun openApp(name: String): Any {
        val all = apps()
        val label = all.keys.firstOrNull { it.equals(name, true) } ?: all.keys.firstOrNull { it.contains(name, true) } ?: error("The app $name is not installed.")
        val i = Desk.app.packageManager.getLaunchIntentForPackage(all[label]!!) ?: error("The app does not open.")
        return show(i)
    }

    /** Starts another app and reads its screen, if Claude may. */
    private fun show(i: Intent): Any {
        val f = java.util.concurrent.CompletableFuture<Throwable?>()
        Desk.main.post { f.complete(runCatching { Desk.app.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }.exceptionOrNull()) }
        f.get(10, TimeUnit.SECONDS)?.let { error("No app on this phone opens that.") }
        val h = Hands.it ?: return "Opened. Its screen cannot be read: using other apps is switched off."
        return h.readWhenReady()
    }

    private fun has(app: String) = Desk.app.packageManager.getLaunchIntentForPackage(app) != null

    private fun openLink(url: String): Any {
        val u = android.net.Uri.parse(url)
        require(u.scheme == "https") { "Only https links can be opened." }
        val yt = u.host in setOf("www.youtube.com", "youtube.com", "m.youtube.com", "youtu.be") && has("com.google.android.youtube")
        return show(Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE).apply { if (yt) setPackage("com.google.android.youtube") })
    }

    private fun openMap(search: String, way: Boolean): Any {
        val q = android.net.Uri.encode(search)
        val l = if (way) null else runCatching { fix() }.getOrNull()
        val i = Intent(Intent.ACTION_VIEW, android.net.Uri.parse(if (way) "https://www.google.com/maps/dir/?api=1&destination=$q" else "geo:${l?.latitude ?: 0},${l?.longitude ?: 0}?q=$q"))
        return show(i.apply { if (has("com.google.android.apps.maps")) setPackage("com.google.android.apps.maps") })
    }

    @SuppressLint("MissingPermission")
    private fun fix(): android.location.Location {
        val m = Desk.app.getSystemService(android.location.LocationManager::class.java)
        val best = m.getProviders(true).mapNotNull { m.getLastKnownLocation(it) }.maxByOrNull { it.time }
        if (best != null && System.currentTimeMillis() - best.time < 6 * 3600_000) return best
        val f = LinkedBlockingQueue<android.location.Location>()
        for (p in m.getProviders(true)) if (p != "passive") m.getCurrentLocation(p, null, pool) { it?.let(f::put) }
        return f.poll(15, TimeUnit.SECONDS) ?: best ?: error("The place is not known right now.")
    }

    @Suppress("DEPRECATION")
    private fun place(): String {
        val l = fix()
        val a = runCatching { android.location.Geocoder(Desk.app).getFromLocation(l.latitude, l.longitude, 1)?.firstOrNull() }.getOrNull()
        return listOfNotNull(a?.postalCode, a?.locality ?: a?.subAdminArea, a?.countryName).joinToString(" ").let { if (it.isEmpty()) "" else "$it, " } + "%.3f, %.3f".format(java.util.Locale.US, l.latitude, l.longitude)
    }
}
