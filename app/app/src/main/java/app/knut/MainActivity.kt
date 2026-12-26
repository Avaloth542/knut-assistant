package app.knut

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Insets
import android.net.Uri
import android.os.Bundle
import android.util.Log
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.webkit.*
import android.widget.Button
import android.widget.FrameLayout
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import org.json.JSONObject
import java.io.File
import java.io.InputStream
import java.io.RandomAccessFile

private const val HOME = "https://appassets.androidplatform.net"

class MainActivity : Activity() {
    private lateinit var root: FrameLayout
    private lateinit var page: WebView
    private var web: WebView? = null
    private var close: Button? = null
    private var ready = false
    private val early = ArrayDeque<String>() // what arrives while the page still loads
    var inFront = false; private set

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Desk.app = applicationContext
        Desk.screen?.finishAndRemoveTask() // there is only one screen: what Claude shows must not land on a hidden one
        Desk.screen = this
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        root = FrameLayout(this).apply { setBackgroundColor(Color.BLACK) }
        page = WebView(this)
        root.addView(page)
        // The page fills the screen up to its edges. Left to itself, Android keeps a black strip along the camera's side.
        // The page hears where the camera is and keeps text and buttons away from it. Only the keyboard takes room.
        window.setDecorFitsSystemWindows(false)
        root.setOnApplyWindowInsetsListener { _, i ->
            val c = i.getInsets(WindowInsets.Type.displayCutout()); val d = resources.displayMetrics.density
            js("safe(${c.left / d},${c.top / d},${c.right / d},${c.bottom / d})")
            root.setPadding(0, 0, 0, i.getInsets(WindowInsets.Type.ime()).bottom)
            WindowInsets.Builder(i).setInsets(WindowInsets.Type.displayCutout(), Insets.NONE).setDisplayCutout(null).build()
        }
        setContentView(root)
        setUp(page)
        page.loadUrl("$HOME/index.html" + Desk.screenQuery)
        val need = arrayOf(Manifest.permission.RECORD_AUDIO, Manifest.permission.CAMERA, Manifest.permission.READ_CALENDAR, Manifest.permission.WRITE_CALENDAR, Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.POST_NOTIFICATIONS)
            .filter { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }
        if (need.isNotEmpty()) requestPermissions(need.toTypedArray(), 1)
        if (Owner.isOwner(this)) Owner.takeOver(this)
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun setUp(w: WebView) {
        w.setBackgroundColor(Color.BLACK)
        w.isVerticalScrollBarEnabled = false; w.isHorizontalScrollBarEnabled = false // the landscape reaches over the edges on purpose
        w.settings.apply { javaScriptEnabled = true; domStorageEnabled = true; mediaPlaybackRequiresUserGesture = false; allowFileAccess = false; allowContentAccess = false; textZoom = 100 }
        // Only our own page can reach the phone's functions: not YouTube, and not the small apps Claude writes.
        check(WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) { "Please update Android System WebView" }
        WebViewCompat.addWebMessageListener(w, "deskNative", setOf(HOME)) { _, m, _, mainFrame, _ ->
            if (mainFrame) JSONObject(m.data ?: "{}").let { j ->
                when (j.getString("name")) {
                    "ready" -> { ready = true; early.forEach { js(it) }; early.clear(); js("linkState(${Desk.link.open})"); js("phoneNotes(${Notes.all(true)})") }
                    "send" -> Desk.link.send(j.getJSONObject("args").toString())
                    else -> Device.call(j.getString("id"), j.getString("name"), j.getJSONObject("args")) { js(it, true) }
                }
            }
        }
        w.webChromeClient = object : WebChromeClient() {
            override fun onConsoleMessage(m: ConsoleMessage): Boolean { if (m.messageLevel() == ConsoleMessage.MessageLevel.ERROR) Log.w(TAG, "page: ${m.message().take(300)} ${m.lineNumber()}"); return true }
        }
        w.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(v: WebView, r: WebResourceRequest) = if (r.url.toString().startsWith("$HOME/")) serve(r) else null
            override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest) = r.isForMainFrame && !r.url.toString().startsWith("$HOME/")
            override fun onRenderProcessGone(v: WebView, d: RenderProcessGoneDetail): Boolean { recreate(); return true }
        }
    }

    private val types = mapOf("html" to "text/html", "js" to "text/javascript", "css" to "text/css", "wasm" to "application/wasm", "woff2" to "font/woff2", "json" to "application/json")

    private fun serve(r: WebResourceRequest): WebResourceResponse {
        val none = WebResourceResponse("text/plain", "utf-8", 404, "Not found", mapOf(), null)
        val path = Uri.decode(r.url.encodedPath ?: "/").removePrefix("/")
        val type = types[path.substringAfterLast('.')] ?: MimeTypeMap.getSingleton().getMimeTypeFromExtension(path.substringAfterLast('.').lowercase()) ?: "application/octet-stream"
        return runCatching {
            if (!path.startsWith("files/")) return WebResourceResponse(type, "utf-8", assets.open("ui/$path"))
            val f = Device.file(path.removePrefix("files/"))
            if (!f.isFile) return none
            // Kept files never run as part of the page.
            val head = mutableMapOf("Accept-Ranges" to "bytes", "Content-Security-Policy" to "sandbox", "X-Content-Type-Options" to "nosniff")
            val range = Regex("bytes=(\\d+)-(\\d*)").find(r.requestHeaders["Range"] ?: r.requestHeaders["range"] ?: "")
            if (range == null) { head["Content-Length"] = f.length().toString(); return WebResourceResponse(type, null, 200, "OK", head, f.inputStream()) }
            val from = range.groupValues[1].toLong(); val to = minOf(range.groupValues[2].toLongOrNull() ?: Long.MAX_VALUE, f.length() - 1)
            if (from > to) return WebResourceResponse(type, null, 416, "Range", mapOf("Content-Range" to "bytes */${f.length()}"), null)
            head["Content-Range"] = "bytes $from-$to/${f.length()}"; head["Content-Length"] = (to - from + 1).toString()
            WebResourceResponse(type, null, 206, "Partial Content", head, Part(f, from, to - from + 1))
        }.getOrElse { none }
    }

    private class Part(f: File, from: Long, private var left: Long) : InputStream() {
        private val r = RandomAccessFile(f, "r").apply { seek(from) }
        override fun read() = if (left <= 0) -1 else { left--; r.read() }
        override fun read(b: ByteArray, o: Int, n: Int): Int { if (left <= 0) return -1; val k = r.read(b, o, minOf(n.toLong(), left).toInt()); if (k > 0) left -= k; return k }
        override fun close() = r.close()
    }

    fun js(call: String, always: Boolean = false) { runOnUiThread { if (ready || always) page.evaluateJavascript(call, null) else if (early.size < 200) early.add(call) } }

    @SuppressLint("SetJavaScriptEnabled", "SetTextI18n")
    fun openWeb(url: String) {
        closeWeb()
        web = WebView(this).apply {
            settings.apply { javaScriptEnabled = true; domStorageEnabled = true; allowFileAccess = false; allowContentAccess = false }
            webViewClient = object : WebViewClient() { override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest) = r.url.scheme !in setOf("https", "http") }
            loadUrl(url)
        }
        root.addView(web)
        val d = resources.displayMetrics.density
        close = Button(this).apply { text = "✕"; textSize = 20f; setTextColor(Color.WHITE); setBackgroundColor(0xE6201E2B.toInt()); setOnClickListener { closeWeb() } }
        root.addView(close, FrameLayout.LayoutParams((56 * d).toInt(), (56 * d).toInt(), Gravity.TOP or Gravity.END).apply { setMargins(0, (12 * d).toInt(), (12 * d).toInt(), 0) })
    }

    fun closeWeb() { web?.let { root.removeView(it); it.destroy() }; close?.let { root.removeView(it) }; web = null; close = null }

    private fun fullScreen() = window.insetsController?.run {
        hide(WindowInsets.Type.systemBars()); systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
    }

    override fun onResume() {
        super.onResume()
        inFront = true
        Hands.it?.say("")
        fullScreen()
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) startForegroundService(Intent(this, DeskService::class.java)) else Desk.link.start()
    }

    override fun onPause() { inFront = false; super.onPause() }
    override fun onWindowFocusChanged(f: Boolean) { super.onWindowFocusChanged(f); if (f) fullScreen() }
    override fun onRequestPermissionsResult(c: Int, p: Array<String>, r: IntArray) { if (inFront && checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) startForegroundService(Intent(this, DeskService::class.java)) }
    @Deprecated("Deprecated in Java") override fun onBackPressed() { if (web != null) closeWeb() else js("document.getElementById('stage-close').click()") }
    override fun onDestroy() { if (Desk.screen === this) Desk.screen = null; closeWeb(); page.destroy(); super.onDestroy() }
}
