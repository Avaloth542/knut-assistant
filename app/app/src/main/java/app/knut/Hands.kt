package app.knut

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.annotation.SuppressLint
import android.content.pm.ActivityInfo
import android.graphics.*
import android.os.Bundle
import android.util.Base64
import android.view.Display
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.widget.TextView
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.util.concurrent.CompletableFuture
import java.util.concurrent.TimeUnit

/** Lets Knut use other apps as a person does: read the screen, tap, type, scroll. */
class Hands : AccessibilityService() {
    companion object {
        @Volatile var it: Hands? = null
        fun need() = it ?: error("Using other apps is switched off. Settings > Accessibility > Knut switches it on.")
    }

    private class Element(val node: AccessibilityNodeInfo, val role: String, val label: String, val box: Rect)
    @Volatile private var seen = listOf<Element>()
    @Volatile var other: String? = null // the app that was in front last, besides this one
    private var bubble: TextView? = null
    private var turner: View? = null
    private val wm get() = getSystemService(WindowManager::class.java)

    override fun onServiceConnected() { it = this; Desk.app = applicationContext; landscape() }
    override fun onDestroy() { it = null; super.onDestroy() }
    override fun onInterrupt() {}
    override fun onAccessibilityEvent(e: AccessibilityEvent) {
        if (e.eventType != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) return
        val p = e.packageName?.toString() ?: return
        if (p != packageName && packageManager.getLaunchIntentForPackage(p) != null) other = p
    }

    /** The dock holds the phone on its side, so every app has to follow. */
    private fun landscape() {
        val p = WindowManager.LayoutParams(1, 1, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE, PixelFormat.TRANSLUCENT)
        p.gravity = Gravity.TOP or Gravity.START
        p.screenOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        turner = View(this).also { v -> runCatching { wm.addView(v, p) }.onFailure { e -> logged("landscape", e) } }
    }

    /** Captions while another app is in front. */
    fun say(text: String) = Desk.main.post {
        bubble?.let { runCatching { wm.removeView(it) } }; bubble = null
        if (text.isBlank() || Desk.screen?.inFront == true) return@post
        val d = resources.displayMetrics.density
        val p = WindowManager.LayoutParams(WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE, PixelFormat.TRANSLUCENT)
        p.gravity = Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL; p.y = (16 * d).toInt()
        bubble = TextView(this).apply {
            this.text = text; textSize = 17f; setTextColor(Color.WHITE); maxWidth = (680 * d).toInt(); setPadding((20 * d).toInt(), (10 * d).toInt(), (20 * d).toInt(), (10 * d).toInt())
            background = android.graphics.drawable.GradientDrawable().apply { setColor(0xFFB4532F.toInt()); cornerRadius = 20 * d }
        }
        runCatching { wm.addView(bubble, p) }
    }

    private fun scan(): Pair<String, List<Element>> {
        val root = rootInActiveWindow
            ?: windows.filter { it.type == android.view.accessibility.AccessibilityWindowInfo.TYPE_APPLICATION }.maxByOrNull { it.layer }?.root
            ?: return "" to emptyList()
        val app = root.packageName?.toString() ?: ""
        val out = mutableListOf<Element>()
        val screen = Rect().also { r -> val b = wm.currentWindowMetrics.bounds; r.set(b) }
        fun words(n: AccessibilityNodeInfo, depth: Int = 0): String {
            if (n.isPassword) return "password"
            val own = (n.contentDescription ?: n.text ?: "").toString().trim()
            if (own.isNotEmpty() || depth > 6) return own
            return (0 until n.childCount).mapNotNull { n.getChild(it) }.map { words(it, depth + 1) }.filter { it.isNotEmpty() }.joinToString(", ")
        }
        fun walk(n: AccessibilityNodeInfo, inside: Boolean, depth: Int) {
            if (out.size >= 140 || depth > 60 || !n.isVisibleToUser) return
            val box = Rect().also { n.getBoundsInScreen(it) }
            val useful = n.isClickable || n.isEditable || n.isCheckable
            if (Rect.intersects(box, screen) && box.width() > 4 && box.height() > 4) {
                val kind = n.className?.toString()?.substringAfterLast('.') ?: ""
                val label = if (n.isEditable) listOf(n.hintText, n.contentDescription, if (n.isPassword) "password" else n.text).filterNotNull().map { it.toString() }.distinct().joinToString(" / ") else words(n)
                val role = when {
                    n.isEditable -> "field"; n.isCheckable -> if (n.isChecked) "switch (on)" else "switch (off)"
                    kind.contains("Button") -> "button"; n.isClickable -> "item"; else -> "text"
                }
                if (useful || !inside && (n.text?.isNotBlank() == true || n.contentDescription?.isNotBlank() == true && n.childCount == 0))
                    out += Element(n, role, label.replace(Regex("\\s+"), " ").take(220), box)
            }
            for (i in 0 until n.childCount) n.getChild(i)?.let { walk(it, inside || n.isClickable, depth + 1) }
        }
        walk(root, false, 0)
        return app to out
    }

    fun read(picture: Boolean = true): JSONObject {
        var (app, list) = scan()
        val end = System.currentTimeMillis() + 6000
        while ((app.isEmpty() || list.isEmpty()) && System.currentTimeMillis() < end) { Thread.sleep(500); scan().let { app = it.first; list = it.second } }
        seen = list
        if (app == packageName) return JSONObject().put("text", "App: $app\nKnut's own screen is in front. Open an app first.")
        val text = "App: $app\n" + list.mapIndexed { i, e -> "${i + 1} ${e.role} \"${e.label.replace('"', '\'')}\"" }.joinToString("\n")
        return JSONObject().put("text", if (list.isEmpty()) "$text(This app does not say what is on its screen; see the picture.)" else text).also { o -> if (picture) shot()?.let { o.put("image", it) } }
    }

    /** Reads an app that is just starting: waits until its screen is there and has stopped growing. */
    fun readWhenReady(): JSONObject {
        val end = System.currentTimeMillis() + 15_000
        var before = -1
        while (System.currentTimeMillis() < end) {
            Thread.sleep(1200)
            val (app, list) = scan()
            if (app.isNotEmpty() && app != packageName && list.size > 1 && list.size == before) break
            before = list.size
        }
        return read()
    }

    private fun shot(): String? {
        val f = CompletableFuture<Bitmap?>()
        takeScreenshot(Display.DEFAULT_DISPLAY, mainExecutor, object : TakeScreenshotCallback {
            override fun onSuccess(r: ScreenshotResult) { f.complete(Bitmap.wrapHardwareBuffer(r.hardwareBuffer, r.colorSpace)?.copy(Bitmap.Config.ARGB_8888, false)); r.hardwareBuffer.close() }
            override fun onFailure(code: Int) { f.complete(null) }
        })
        val b = runCatching { f.get(5, TimeUnit.SECONDS) }.getOrNull() ?: return null
        val k = 1100f / maxOf(b.width, b.height)
        val s = Bitmap.createScaledBitmap(b, (b.width * k).toInt(), (b.height * k).toInt(), true)
        return Base64.encodeToString(ByteArrayOutputStream().also { s.compress(Bitmap.CompressFormat.JPEG, 70, it) }.toByteArray(), Base64.NO_WRAP)
    }

    private fun element(n: Int): Element {
        val e = seen.getOrNull(n - 1) ?: error("There is no element $n. Read the screen first.")
        if (e.node.refresh() && e.node.isVisibleToUser) return e
        // The screen was drawn anew meanwhile: only the very same thing will do.
        return scan().second.filter { it.label == e.label && it.role == e.role }.singleOrNull() ?: error("The screen has changed. Read it again.")
    }

    fun tap(n: Int, long: Boolean): JSONObject {
        val e = element(n)
        val act = if (long) AccessibilityNodeInfo.ACTION_LONG_CLICK else AccessibilityNodeInfo.ACTION_CLICK
        var at: AccessibilityNodeInfo? = e.node
        while (at != null && !at.isClickable) at = at.parent
        val before = scan().second.map { it.label }
        if (at?.performAction(act) != true) press(e.box, if (long) 700 else 60)
        val end = System.currentTimeMillis() + 5000
        do Thread.sleep(700) while (System.currentTimeMillis() < end && scan().second.map { it.label } == before)
        Thread.sleep(800)
        return read().put("tapped", e.label)
    }

    private fun press(box: Rect, ms: Long) = gesture(Path().apply { moveTo(box.exactCenterX(), box.exactCenterY()) }, ms)
    private fun gesture(p: Path, ms: Long) {
        val done = CompletableFuture<Boolean>()
        val ok = dispatchGesture(GestureDescription.Builder().addStroke(GestureDescription.StrokeDescription(p, 0, ms)).build(), object : GestureResultCallback() {
            override fun onCompleted(g: GestureDescription?) { done.complete(true) }
            override fun onCancelled(g: GestureDescription?) { done.complete(false) }
        }, null)
        if (!ok || !runCatching { done.get(5, TimeUnit.SECONDS) }.getOrDefault(false)) error("The touch did not go through.")
    }

    fun type(n: Int, text: String, submit: Boolean): JSONObject {
        val e = element(n)
        if (e.node.isPassword) error("Passwords are for the user to type.")
        if (!e.node.isEditable) error("Element $n is not a field to write in.")
        e.node.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
        if (!e.node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, Bundle().apply { putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text) })) error("The field does not take text.")
        if (submit) { Thread.sleep(300); e.node.refresh(); if (!e.node.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.id)) return read().put("text", "Written, but enter did nothing. Tap the search button.\n") }
        Thread.sleep(1500)
        return read()
    }

    fun scroll(way: String): JSONObject {
        val s = wm.currentWindowMetrics.bounds; val w = s.width().toFloat(); val h = s.height().toFloat()
        val (a, b) = when (way) {
            "up" -> PointF(w * .4f, h * .3f) to PointF(w * .4f, h * .8f); "left" -> PointF(w * .25f, h * .5f) to PointF(w * .75f, h * .5f)
            "right" -> PointF(w * .75f, h * .5f) to PointF(w * .25f, h * .5f); else -> PointF(w * .4f, h * .8f) to PointF(w * .4f, h * .3f)
        }
        gesture(Path().apply { moveTo(a.x, a.y); lineTo(b.x, b.y) }, 350)
        Thread.sleep(900)
        return read()
    }

    fun key(k: String): JSONObject {
        performGlobalAction(when (k) { "home" -> { Desk.toFront(); return JSONObject().put("text", "Back on Knut's home screen.") }; "recents" -> GLOBAL_ACTION_RECENTS; else -> GLOBAL_ACTION_BACK })
        Thread.sleep(900)
        return read()
    }
}
