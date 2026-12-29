package com.ubetra.smartcensor

import android.content.Context
import android.graphics.Bitmap
import android.os.Handler
import android.os.Looper
import java.security.MessageDigest
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

object SmartCensorEngine {
    private val main = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadExecutor()
    private val looping = AtomicBoolean(false)
    private var detector: NsfwTfliteDetector? = null
    private var overlay: SmartCensorOverlay? = null
    private var lastHash = ""
    private var lastBoxes: List<CensorBox> = emptyList()
    private var appContext: Context? = null

    fun ensureRunning(context: Context) {
        try {
            appContext = context.applicationContext
            if (!SmartCensorStore.enabled(context)) return
            if (!looping.compareAndSet(false, true)) return
            worker.execute {
                try {
                    loop()
                } catch (t: Throwable) {
                    android.util.Log.e("UbetraSmartCensor", "Smart censor loop stopped", t)
                    looping.set(false)
                }
            }
        } catch (t: Throwable) {
            android.util.Log.e("UbetraSmartCensor", "Could not start Smart censor loop", t)
        }
    }

    fun stopLoop() {
        looping.set(false)
        hideOverlay()
    }

    fun hideOverlay() {
        main.post { overlay?.hide() }
    }

    private fun loop() {
        val ctx = appContext ?: return
        if (detector == null) {
            detector = try {
                NsfwTfliteDetector(ctx)
            } catch (t: Throwable) {
                android.util.Log.e("UbetraSmartCensor", "Smart censor model failed to load", t)
                SmartCensorStore.setLastError(ctx, "Detection model failed to load: " + SmartCensorCaptureService.describe(t))
                looping.set(false)
                return
            }
        }
        if (overlay == null) overlay = SmartCensorOverlay(ctx)
        while (looping.get()) {
            try {
                tick(ctx)
            } catch (t: Throwable) {
                android.util.Log.w("UbetraSmartCensor", "Smart censor tick failed", t)
            }
            val delay = if (lastHash.isNotEmpty()) 320L else 450L
            try {
                Thread.sleep(delay)
            } catch (_: InterruptedException) {
                break
            }
        }
    }

    private fun tick(ctx: Context) {
        if (!SmartCensorStore.enabled(ctx) || SmartCensorStore.paused(ctx)) {
            hideOverlay()
            return
        }
        val pkg = SmartCensorAccessibilityService.foregroundPackage
        if (pkg.isNotBlank() && SmartCensorStore.denyPackages(ctx).contains(pkg)) {
            hideOverlay()
            return
        }
        val frame = grabFrame() ?: return
        if (isMostlyBlack(frame)) {
            frame.recycle()
            hideOverlay()
            return
        }
        val hash = frameHash(frame)
        val boxes = if (hash == lastHash) {
            lastBoxes
        } else {
            lastHash = hash
            detector?.detect(frame, SmartCensorStore.threshold(ctx)) ?: emptyList()
        }
        lastBoxes = boxes
        val w = frame.width
        val h = frame.height
        frame.recycle()
        main.post {
            if (boxes.isEmpty()) overlay?.hide()
            else overlay?.show(boxes, w, h)
        }
        if (hash == lastHash) {
            try {
                Thread.sleep(700)
            } catch (_: InterruptedException) {
            }
        }
    }

    private fun grabFrame(): Bitmap? {
        SmartCensorCaptureService.instance?.latestBitmap()?.let { return it }
        val service = SmartCensorAccessibilityService.instance ?: return null
        val lock = Object()
        var out: Bitmap? = null
        service.captureFallback { bmp ->
            synchronized(lock) {
                out = bmp
                lock.notifyAll()
            }
        }
        synchronized(lock) {
            if (out == null) lock.wait(1200)
        }
        return out
    }

    private fun isMostlyBlack(bitmap: Bitmap): Boolean {
        val sample = Bitmap.createScaledBitmap(bitmap, 12, 12, true)
        var dark = 0
        for (y in 0 until 12) {
            for (x in 0 until 12) {
                val c = sample.getPixel(x, y)
                val r = (c shr 16) and 0xFF
                val g = (c shr 8) and 0xFF
                val b = c and 0xFF
                if (r + g + b < 24) dark++
            }
        }
        sample.recycle()
        return dark > 130
    }

    private fun frameHash(bitmap: Bitmap): String {
        val sample = Bitmap.createScaledBitmap(bitmap, 16, 16, true)
        val bytes = ByteArray(16 * 16 * 4)
        var i = 0
        for (y in 0 until 16) {
            for (x in 0 until 16) {
                val c = sample.getPixel(x, y)
                bytes[i++] = ((c shr 16) and 0xFF).toByte()
                bytes[i++] = ((c shr 8) and 0xFF).toByte()
                bytes[i++] = (c and 0xFF).toByte()
                bytes[i++] = ((c shr 24) and 0xFF).toByte()
            }
        }
        sample.recycle()
        return MessageDigest.getInstance("MD5").digest(bytes).joinToString("") { "%02x".format(it) }
    }
}
