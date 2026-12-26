package app.knut

import android.annotation.SuppressLint
import android.app.*
import android.app.admin.DeviceAdminReceiver
import android.app.admin.DevicePolicyManager
import android.app.admin.SystemUpdatePolicy
import android.content.*
import android.content.pm.ServiceInfo
import android.os.*
import android.provider.Settings
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import org.json.JSONArray
import org.json.JSONObject

const val TAG = "Knut"

/** What the parts share. */
@SuppressLint("StaticFieldLeak")
object Desk {
    lateinit var app: Context
    var screen: MainActivity? = null
    val main = Handler(Looper.getMainLooper())
    val prefs: SharedPreferences get() = app.getSharedPreferences("desk", Context.MODE_PRIVATE)
    /** Which screen this is: "" for the phone, "echo" for a small display that shows only Knut. */
    val screenQuery get() = prefs.getString("screen", "")!!.let { if (it.isEmpty()) "" else "?screen=$it" }
    val link by lazy { Link() }
    val voice by lazy { Voice() }
    val ears by lazy { Ears() }

    // While you talk with Claude, other apps' sound waits.
    private val focus by lazy {
        android.media.AudioFocusRequest.Builder(android.media.AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
            .setAudioAttributes(android.media.AudioAttributes.Builder().setUsage(android.media.AudioAttributes.USAGE_ASSISTANT).setContentType(android.media.AudioAttributes.CONTENT_TYPE_SPEECH).build()).build()
    }
    @Volatile private var holding = false
    fun hold(on: Boolean) {
        val am = app.getSystemService(android.media.AudioManager::class.java)
        if (on && screen?.inFront != true) { holding = true; am.requestAudioFocus(focus) } else if (!on && holding) { holding = false; am.abandonAudioFocusRequest(focus) }
    }

    // While something new is announced, other apps' sound is only quieter.
    private val softer by lazy {
        android.media.AudioFocusRequest.Builder(android.media.AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
            .setAudioAttributes(android.media.AudioAttributes.Builder().setUsage(android.media.AudioAttributes.USAGE_ASSISTANT).setContentType(android.media.AudioAttributes.CONTENT_TYPE_SONIFICATION).build()).build()
    }
    fun duck(on: Boolean) {
        val am = app.getSystemService(android.media.AudioManager::class.java)
        if (on && screen?.inFront != true) am.requestAudioFocus(softer) else if (!on) am.abandonAudioFocusRequest(softer)
    }

    fun js(call: String) = main.post { screen?.js(call) }
    /** How loud it is at this moment, 0 to 1, for the mascot. Kept nowhere; dropped when nobody sees the screen. */
    fun loud(v: Float) { main.post { screen?.takeIf { it.inFront }?.js("loud(%.2f)".format(java.util.Locale.US, v.coerceIn(0f, 1f))) } }
    @Volatile var busy = false // Claude listens, thinks, talks or rings: a plain "stop" counts

    /** As home screen the app must be opened as the home screen, or Android makes a second one next to it. */
    fun open(): Intent {
        val home = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME)
        val isHome = app.packageManager.resolveActivity(home, android.content.pm.PackageManager.MATCH_DEFAULT_ONLY)?.activityInfo?.packageName == app.packageName
        return (if (isHome) home else Intent(app, MainActivity::class.java)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    }
    fun toFront() = main.post { if (screen?.inFront != true) app.startActivity(open()) }

    /** Pauses what another app plays. */
    fun pauseMedia() {
        val am = app.getSystemService(android.media.AudioManager::class.java)
        for (a in intArrayOf(android.view.KeyEvent.ACTION_DOWN, android.view.KeyEvent.ACTION_UP)) am.dispatchMediaKeyEvent(android.view.KeyEvent(a, android.view.KeyEvent.KEYCODE_MEDIA_PAUSE))
    }
}

/** Keeps listening and stays connected, also while another app is in front. */
class DeskService : Service() {
    override fun onBind(i: Intent?) = null
    override fun onStartCommand(i: Intent?, flags: Int, id: Int): Int {
        getSystemService(NotificationManager::class.java).createNotificationChannel(NotificationChannel("on", "Knut", NotificationManager.IMPORTANCE_MIN))
        Desk.app = applicationContext
        val open = PendingIntent.getActivity(this, 0, Desk.open(), PendingIntent.FLAG_IMMUTABLE)
        startForeground(1, Notification.Builder(this, "on").setSmallIcon(R.drawable.icon).setContentTitle("Knut").setContentIntent(open).build(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE)
        Desk.link.start()
        Desk.ears.start()
        return START_STICKY
    }
}

class Boot : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        Desk.app = c.applicationContext
        if (i.action in setOf(Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED) && Settings.canDrawOverlays(c)) Desk.toFront()
    }
}

/** Sent by tools/install_phone.py over the cable. */
class Setup : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        Desk.app = c.applicationContext
        when (i.action) {
            "desk.PAIR" -> {
                Desk.prefs.edit().putString("host", i.getStringExtra("host")).putInt("port", i.getIntExtra("port", 10443))
                    .putString("key", i.getStringExtra("key")).putString("pin", i.getStringExtra("pin")).commit()
                i.getStringExtra("screen")?.let { s -> Desk.prefs.edit().putString("screen", if (s == "echo") s else "").commit(); Desk.main.post { Desk.screen?.recreate() } }
                Desk.link.restart()
                resultData = "paired"
            }
            "desk.KIOSK" -> resultData = if (Owner.takeOver(c)) "on" else "not the owner"
            "desk.RELEASE" -> { Owner.release(c); resultData = "released" }
            "desk.STATUS" -> resultData = "link=${if (Desk.link.open) "computer" else "offline"}; hands=${Hands.it != null}"
            "desk.SEE" -> { val wait = goAsync(); Thread { wait.resultData = runCatching { Eye.sees(i.getStringExtra("file") ?: "") }.getOrElse { "$it" }; wait.finish() }.start() }
            "desk.HEAR" -> { val wait = goAsync(); Thread { wait.resultData = Desk.ears.hears(i.getStringExtra("file") ?: ""); wait.finish() }.start() }
        }
    }
}

/** With device owner rights the phone is Claude's alone: no lock screen, no status bar, nothing else on top. */
class Owner : DeviceAdminReceiver() {
    companion object {
        fun isOwner(c: Context) = c.getSystemService(DevicePolicyManager::class.java).isDeviceOwnerApp(c.packageName)

        fun takeOver(c: Context): Boolean {
            if (!isOwner(c)) return false
            val d = c.getSystemService(DevicePolicyManager::class.java)
            val me = ComponentName(c, Owner::class.java)
            val apps = c.packageManager.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0).map { it.activityInfo.packageName }
            d.setLockTaskPackages(me, (apps + c.packageName + "com.google.android.gms" + "com.google.android.permissioncontroller").distinct().toTypedArray())
            d.setLockTaskFeatures(me, DevicePolicyManager.LOCK_TASK_FEATURE_HOME or DevicePolicyManager.LOCK_TASK_FEATURE_GLOBAL_ACTIONS)
            d.setKeyguardDisabled(me, true)
            d.setGlobalSetting(me, Settings.Global.STAY_ON_WHILE_PLUGGED_IN, "15")
            d.setSystemUpdatePolicy(me, SystemUpdatePolicy.createWindowedInstallPolicy(180, 300))
            d.addPersistentPreferredActivity(me, IntentFilter(Intent.ACTION_MAIN).apply { addCategory(Intent.CATEGORY_HOME); addCategory(Intent.CATEGORY_DEFAULT) }, ComponentName(c, MainActivity::class.java))
            Desk.main.post { runCatching { Desk.screen?.startLockTask() } }
            return true
        }

        @Suppress("DEPRECATION")
        fun release(c: Context) {
            if (!isOwner(c)) return
            val d = c.getSystemService(DevicePolicyManager::class.java)
            val me = ComponentName(c, Owner::class.java)
            Desk.main.post {
                runCatching { Desk.screen?.stopLockTask() }
                d.clearPackagePersistentPreferredActivities(me, c.packageName)
                d.setLockTaskPackages(me, arrayOf())
                d.setKeyguardDisabled(me, false)
                d.clearDeviceOwnerApp(c.packageName)
            }
        }
    }
}

/** Notifications: those that mean "you are needed" go on the home screen. */
class Notes : NotificationListenerService() {
    companion object {
        var it: Notes? = null
        private val SHOWN = setOf("com.anthropic.claude", "com.google.android.calendar", "com.google.android.apps.tasks")

        fun all(shownOnly: Boolean): JSONArray {
            val out = JSONArray()
            val n = it ?: return out
            for (s in runCatching { n.activeNotifications }.getOrNull() ?: return out) {
                if (s.isOngoing || s.packageName == n.packageName || s.notification.flags and Notification.FLAG_GROUP_SUMMARY != 0) continue
                if (shownOnly && s.packageName !in SHOWN) continue
                val e = s.notification.extras
                val app = runCatching { n.packageManager.getApplicationLabel(n.packageManager.getApplicationInfo(s.packageName, 0)).toString() }.getOrDefault(s.packageName)
                out.put(JSONObject().put("key", s.key).put("app", app).put("title", e.getCharSequence(Notification.EXTRA_TITLE)?.toString() ?: "")
                    .put("text", (e.getCharSequence(Notification.EXTRA_BIG_TEXT) ?: e.getCharSequence(Notification.EXTRA_TEXT))?.toString()?.take(400) ?: ""))
            }
            return out
        }

        fun open(key: String) { it?.activeNotifications?.firstOrNull { s -> s.key == key }?.let { s -> s.notification.contentIntent?.send() } }
    }

    private fun tell() { Desk.js("phoneNotes(${all(true)})") }
    override fun onListenerConnected() { it = this; tell() }
    override fun onListenerDisconnected() { it = null }
    override fun onNotificationPosted(s: StatusBarNotification) = tell()
    override fun onNotificationRemoved(s: StatusBarNotification) = tell()
}

fun logged(what: String, e: Throwable) { Log.w(TAG, "$what: ${e.javaClass.simpleName} ${e.message}") }
