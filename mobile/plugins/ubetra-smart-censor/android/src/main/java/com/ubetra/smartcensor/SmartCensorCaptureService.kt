package com.ubetra.smartcensor

import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.Looper
import android.util.Log
import androidx.core.app.NotificationCompat

/**
 * Foreground service that owns the MediaProjection screen capture.
 *
 * Android 14+ rules enforced here:
 *  - the service is promoted to a foreground service of type mediaProjection
 *    AFTER the user grants consent and BEFORE getMediaProjection();
 *  - each consent token is used exactly once (never stored / reused);
 *  - mediaProjection.registerCallback() runs BEFORE createVirtualDisplay();
 *  - only one createVirtualDisplay() per projection; later size changes use resize();
 *  - every failure is caught and recorded so the app shows an error instead of crashing
 *    (a crash would also kill the accessibility service).
 */
class SmartCensorCaptureService : Service() {
    private var projection: MediaProjection? = null
    private var projectionCallback: MediaProjection.Callback? = null
    private var virtualDisplay: VirtualDisplay? = null
    private var reader: ImageReader? = null
    private var captureThread: HandlerThread? = null
    private var captureHandler: Handler? = null
    private val main = Handler(Looper.getMainLooper())
    private val readerLock = Any()
    private var loggedFirstFrame = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        instance = this
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        try {
            handleStart(intent)
        } catch (t: Throwable) {
            Log.e(TAG, "Smart censor service start failed", t)
            SmartCensorStore.setLastError(this, "Screen capture failed: " + describe(t))
            releaseProjection()
            running = false
            stopSelfSafely()
        }
        return START_NOT_STICKY
    }

    private fun handleStart(intent: Intent?) {
        when (intent?.action) {
            ACTION_STOP -> {
                // Satisfy the foreground-service start contract even if Stop arrives first.
                try {
                    promoteForeground(projection != null)
                } catch (t: Throwable) {
                    Log.w(TAG, "Stop: foreground promotion failed", t)
                }
                SmartCensorStore.setEnabled(this, false)
                SmartCensorEngine.stopLoop()
                releaseProjection()
                stopSelfSafely()
                return
            }
            ACTION_PAUSE -> {
                SmartCensorStore.setPaused(this, true)
                SmartCensorEngine.hideOverlay()
                promoteForeground(projection != null)
                return
            }
            ACTION_RESUME -> {
                SmartCensorStore.setPaused(this, false)
                promoteForeground(projection != null)
                SmartCensorEngine.ensureRunning(this)
                return
            }
        }
        val resultCode = intent?.getIntExtra(EXTRA_CODE, 0) ?: 0
        val data: Intent? = if (Build.VERSION.SDK_INT >= 33) {
            intent?.getParcelableExtra(EXTRA_DATA, Intent::class.java)
        } else {
            @Suppress("DEPRECATION")
            intent?.getParcelableExtra(EXTRA_DATA)
        }
        // Drop the token from the start intent so it cannot be reused later.
        intent?.removeExtra(EXTRA_DATA)
        intent?.removeExtra(EXTRA_CODE)

        if (resultCode == Activity.RESULT_OK && data != null) {
            // Consent was just granted: become a mediaProjection foreground service first.
            promoteForeground(true)
            startProjection(resultCode, data)
        } else if (projection != null) {
            promoteForeground(true)
        } else {
            // No capture session (fallback mode uses accessibility screenshots).
            promoteForeground(false)
        }
        SmartCensorEngine.ensureRunning(this)
    }

    override fun onDestroy() {
        SmartCensorEngine.stopLoop()
        releaseProjection()
        running = false
        if (instance === this) instance = null
        super.onDestroy()
    }

    private fun startProjection(resultCode: Int, data: Intent) {
        // A new consent replaces any previous session; the old token is never reused.
        releaseProjection()
        val mgr = getSystemService(MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
        val proj = mgr.getMediaProjection(resultCode, data)
            ?: throw IllegalStateException("Android did not return a screen capture session")
        projection = proj

        val callback = object : MediaProjection.Callback() {
            override fun onStop() {
                Log.i(TAG, "MediaProjection stopped by system or user")
                main.post {
                    if (projection === proj) {
                        releaseProjection()
                        running = false
                        SmartCensorStore.setLastError(
                            this@SmartCensorCaptureService,
                            "Screen capture was stopped. Tap Screen capture to start it again.",
                        )
                        // Keep censoring with accessibility screenshots when available.
                        if (SmartCensorAccessibilityService.instance == null) {
                            stopSelfSafely()
                        } else {
                            try {
                                promoteForeground(false)
                            } catch (t: Throwable) {
                                Log.w(TAG, "Could not switch foreground type", t)
                            }
                        }
                    }
                }
            }

            override fun onCapturedContentResize(width: Int, height: Int) {
                // Android 14+ single-app (partial) sharing reports the captured window size.
                if (width <= 0 || height <= 0) return
                main.post {
                    if (projection === proj) resizeCapture(width, height)
                }
            }
        }
        // Must be registered before createVirtualDisplay on Android 14+.
        proj.registerCallback(callback, main)
        projectionCallback = callback

        val thread = HandlerThread("ubetra-censor-capture").also { it.start() }
        captureThread = thread
        captureHandler = Handler(thread.looper)

        val metrics = resources.displayMetrics
        val width = metrics.widthPixels.coerceAtLeast(2)
        val height = metrics.heightPixels.coerceAtLeast(2)
        val density = metrics.densityDpi
        val newReader = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, 3)
        synchronized(readerLock) { reader = newReader }
        virtualDisplay = proj.createVirtualDisplay(
            "ubetra-smart-censor",
            width,
            height,
            density,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
            newReader.surface,
            null,
            captureHandler,
        ) ?: throw IllegalStateException("Could not create the screen capture display")
        running = true
        SmartCensorStore.setLastError(this, "")
        Log.i(TAG, "Screen capture started " + width + "x" + height)
    }

    private fun resizeCapture(width: Int, height: Int) {
        try {
            val vd = virtualDisplay ?: return
            val old = synchronized(readerLock) { reader }
            if (old != null && old.width == width && old.height == height) return
            val newReader = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, 3)
            vd.resize(width, height, resources.displayMetrics.densityDpi)
            vd.surface = newReader.surface
            synchronized(readerLock) { reader = newReader }
            try {
                old?.close()
            } catch (_: Throwable) {
            }
            Log.i(TAG, "Capture resized to " + width + "x" + height)
        } catch (t: Throwable) {
            Log.w(TAG, "Capture resize failed", t)
        }
    }

    private fun releaseProjection() {
        val proj = projection
        projection = null
        try {
            projectionCallback?.let { proj?.unregisterCallback(it) }
        } catch (_: Throwable) {
        }
        projectionCallback = null
        try {
            virtualDisplay?.release()
        } catch (_: Throwable) {
        }
        virtualDisplay = null
        synchronized(readerLock) {
            try {
                reader?.close()
            } catch (_: Throwable) {
            }
            reader = null
        }
        try {
            proj?.stop()
        } catch (_: Throwable) {
        }
        try {
            captureThread?.quitSafely()
        } catch (_: Throwable) {
        }
        captureThread = null
        captureHandler = null
    }

    private fun stopSelfSafely() {
        try {
            stopForeground(STOP_FOREGROUND_REMOVE)
        } catch (_: Throwable) {
        }
        stopSelf()
    }

    fun latestBitmap(): Bitmap? {
        synchronized(readerLock) {
            val r = reader ?: return null
            val image = try {
                r.acquireLatestImage()
            } catch (_: Throwable) {
                null
            } ?: return null
            return try {
                val plane = image.planes[0]
                val buffer = plane.buffer
                buffer.rewind()
                val pixelStride = plane.pixelStride
                val rowStride = plane.rowStride
                if (pixelStride <= 0) return null
                if (!loggedFirstFrame) {
                    loggedFirstFrame = true
                    Log.i(TAG, "First projection frame: " + image.width + "x" + image.height + " pixelStride=" + pixelStride + " rowStride=" + rowStride)
                }
                val rowPadding = rowStride - pixelStride * image.width
                val bitmap = Bitmap.createBitmap(
                    image.width + rowPadding / pixelStride,
                    image.height,
                    Bitmap.Config.ARGB_8888,
                )
                bitmap.copyPixelsFromBuffer(buffer)
                Bitmap.createBitmap(bitmap, 0, 0, image.width, image.height).also {
                    if (it !== bitmap) bitmap.recycle()
                }
            } catch (_: Throwable) {
                null
            } finally {
                try {
                    image.close()
                } catch (_: Throwable) {
                }
            }
        }
    }

    private fun promoteForeground(mediaProjection: Boolean) {
        val nm = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL, getString(R.string.smart_censor_channel), NotificationManager.IMPORTANCE_LOW)
            )
        }
        val pauseIntent = PendingIntent.getService(
            this,
            1,
            Intent(this, SmartCensorCaptureService::class.java).setAction(
                if (SmartCensorStore.paused(this)) ACTION_RESUME else ACTION_PAUSE
            ),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val stopIntent = PendingIntent.getService(
            this,
            2,
            Intent(this, SmartCensorCaptureService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val notification: Notification = NotificationCompat.Builder(this, CHANNEL)
            .setContentTitle("UBETRA Smart censor")
            .setContentText(if (SmartCensorStore.paused(this)) "Paused" else "Watching this phone on-device")
            .setSmallIcon(android.R.drawable.ic_menu_view)
            .setOngoing(true)
            .addAction(0, if (SmartCensorStore.paused(this)) "Resume" else "Pause", pauseIntent)
            .addAction(0, "Stop", stopIntent)
            .build()
        if (Build.VERSION.SDK_INT >= 29) {
            val type = if (mediaProjection) {
                ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION
            } else {
                ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
            }
            startForeground(NOTIF_ID, notification, type)
        } else {
            startForeground(NOTIF_ID, notification)
        }
    }

    companion object {
        private const val TAG = "UbetraSmartCensor"
        const val CHANNEL = "ubetra_smart_censor"
        const val NOTIF_ID = 7142
        const val ACTION_STOP = "com.ubetra.smartcensor.STOP"
        const val ACTION_PAUSE = "com.ubetra.smartcensor.PAUSE"
        const val ACTION_RESUME = "com.ubetra.smartcensor.RESUME"
        const val EXTRA_CODE = "code"
        const val EXTRA_DATA = "data"
        @Volatile var running = false
        @Volatile var instance: SmartCensorCaptureService? = null

        fun describe(t: Throwable): String {
            val msg = t.message?.take(160).orEmpty()
            return if (msg.isBlank()) t.javaClass.simpleName else t.javaClass.simpleName + ": " + msg
        }

        /** Returns false (and records an error) instead of throwing if Android refuses the start. */
        fun start(context: Context, resultCode: Int, data: Intent): Boolean {
            val intent = Intent(context, SmartCensorCaptureService::class.java)
            intent.putExtra(EXTRA_CODE, resultCode)
            intent.putExtra(EXTRA_DATA, data)
            return startIntent(context, intent)
        }

        fun startWithoutProjection(context: Context): Boolean {
            if (instance != null) return true
            return startIntent(context, Intent(context, SmartCensorCaptureService::class.java))
        }

        private fun startIntent(context: Context, intent: Intent): Boolean {
            return try {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    context.startForegroundService(intent)
                } else {
                    context.startService(intent)
                }
                true
            } catch (t: Throwable) {
                Log.e(TAG, "Could not start Smart censor service", t)
                SmartCensorStore.setLastError(context, "Could not start screen capture: " + describe(t))
                false
            }
        }
    }
}

