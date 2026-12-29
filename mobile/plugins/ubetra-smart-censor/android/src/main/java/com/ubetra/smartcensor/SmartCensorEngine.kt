package com.ubetra.smartcensor

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Color
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import com.getcapacitor.JSObject
import java.security.MessageDigest
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

object SmartCensorEngine {
    private const val TAG = "UbetraSmartCensor"
    private val main = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadExecutor()
    private val looping = AtomicBoolean(false)
    private var detector: NsfwTfliteDetector? = null
    private var overlay: SmartCensorOverlay? = null
    private var lastHash = ""
    private var lastBoxes: List<CensorBox> = emptyList()
    private var lastFrameW = 1
    private var lastFrameH = 1
    private var lastPackage = ""
    private var lastFrameAtMs = 0L
    private var overlayShownAtMs = 0L
    private var lastWindowEventSeenMs = 0L
    private var testOverlayActive = false
    private var appContext: Context? = null

    @Volatile var framesProcessed: Long = 0L
        private set
    @Volatile var detectionsCount: Long = 0L
        private set
    @Volatile var lastScores: String = "No frames scanned yet"
        private set
    @Volatile var lastFrameSource: String = "none"
        private set
    @Volatile var lastFrameSize: String = ""
        private set
    @Volatile var lastBoxCount: Int = 0
        private set
    @Volatile var lastInferMs: Long = 0L
        private set
    @Volatile var modelLoaded: Boolean = false
        private set

    fun overlayAttached(): Boolean = overlay?.isShowing == true
    fun overlayTypeName(): String = overlay?.activeTypeName ?: "none"

    fun ensureRunning(context: Context) {
        try {
            appContext = context.applicationContext
            if (!SmartCensorStore.enabled(context)) {
                Log.d(TAG, "ensureRunning skipped: enabled=false")
                return
            }
            if (!looping.compareAndSet(false, true)) return
            Log.i(TAG, "Starting Smart censor scan loop")
            worker.execute {
                try {
                    loop()
                } catch (t: Throwable) {
                    Log.e(TAG, "Smart censor loop stopped", t)
                    SmartCensorStore.setLastError(context.applicationContext, "Scan loop stopped: " + SmartCensorCaptureService.describe(t))
                    looping.set(false)
                }
            }
        } catch (t: Throwable) {
            Log.e(TAG, "Could not start Smart censor loop", t)
        }
    }

    fun stopLoop() {
        looping.set(false)
        lastBoxes = emptyList()
        lastBoxCount = 0
        lastHash = ""
        hideOverlay()
    }

    fun hideOverlay() {
        main.post {
            if (!testOverlayActive) {
                overlay?.hide()
            }
        }
    }

    fun runSelfTest(context: Context): JSObject {
        val ctx = context.applicationContext
        val out = JSObject()
        val det = ensureDetector(ctx)
        if (det == null) {
            out.put("ok", false)
            out.put("modelLoaded", false)
            out.put("overlayShown", false)
            out.put("error", SmartCensorStore.lastError(ctx).ifBlank { "Could not load TFLite model" })
            return out
        }
        // Build a safe synthetic 224x224 color gradient test image in memory.
        val bmp = Bitmap.createBitmap(224, 224, Bitmap.Config.ARGB_8888)
        for (y in 0 until 224) {
            for (x in 0 until 224) {
                bmp.setPixel(x, y, Color.rgb(x, y, (x + y) / 2))
            }
        }
        val score = try {
            det.classifySingle(bmp, SmartCensorStore.threshold(ctx))
        } catch (t: Throwable) {
            bmp.recycle()
            Log.e(TAG, "Self-test inference failed", t)
            out.put("ok", false)
            out.put("modelLoaded", true)
            out.put("overlayShown", false)
            out.put("error", "Inference failed: " + SmartCensorCaptureService.describe(t))
            return out
        }
        bmp.recycle()
        lastScores = "Test: " + score.summary()
        lastInferMs = score.inferMs
        Log.i(TAG, "Self-test inference OK: " + score.summary())

        if (overlay == null) overlay = SmartCensorOverlay(ctx)
        val latch = CountDownLatch(1)
        var shown = false
        var typeName = "none"
        main.post {
            try {
                testOverlayActive = true
                overlay?.hide()
                shown = overlay?.show(
                    listOf(CensorBox(120, 320, 960, 760)),
                    1080,
                    1920,
                    "Smart censor overlay test",
                ) == true
                typeName = overlay?.activeTypeName ?: "none"
            } finally {
                latch.countDown()
            }
        }
        latch.await(2, TimeUnit.SECONDS)
        if (shown) {
            main.postDelayed({
                testOverlayActive = false
                if (lastBoxes.isEmpty()) {
                    overlay?.hide()
                } else {
                    overlay?.hide()
                    overlay?.show(lastBoxes, lastFrameW, lastFrameH, "Smart censor")
                }
            }, 3000L)
        } else {
            testOverlayActive = false
        }
        out.put("ok", shown)
        out.put("modelLoaded", true)
        out.put("inferMs", score.inferMs)
        out.put("scores", score.summary())
        out.put("overlayShown", shown)
        out.put("overlayType", typeName)
        if (!shown) {
            out.put("error", SmartCensorStore.lastError(ctx).ifBlank { "Overlay could not be shown" })
        }
        return out
    }

    private fun ensureDetector(ctx: Context): NsfwTfliteDetector? {
        detector?.let { return it }
        return try {
            val loaded = NsfwTfliteDetector(ctx)
            detector = loaded
            modelLoaded = true
            loaded
        } catch (t: Throwable) {
            modelLoaded = false
            Log.e(TAG, "Smart censor model failed to load", t)
            SmartCensorStore.setLastError(ctx, "Detection model failed to load: " + SmartCensorCaptureService.describe(t))
            null
        }
    }

    private fun loop() {
        val ctx = appContext ?: return
        if (ensureDetector(ctx) == null) {
            looping.set(false)
            return
        }
        if (overlay == null) overlay = SmartCensorOverlay(ctx)
        while (looping.get()) {
            var sleepMs = 350L
            try {
                sleepMs = tick(ctx)
            } catch (t: Throwable) {
                Log.w(TAG, "Smart censor tick failed", t)
            }
            try {
                Thread.sleep(sleepMs)
            } catch (_: InterruptedException) {
                break
            }
        }
    }

    private fun tick(ctx: Context): Long {
        if (!SmartCensorStore.enabled(ctx) || SmartCensorStore.paused(ctx)) {
            if (lastBoxes.isNotEmpty()) {
                lastBoxes = emptyList()
                lastBoxCount = 0
                hideOverlay()
            }
            return 500L
        }
        val pkg = SmartCensorAccessibilityService.foregroundPackage
        if (pkg.isNotBlank() && pkg != lastPackage) {
            // Foreground app changed: clear any previous overlay immediately so we scan the new app cleanly.
            lastPackage = pkg
            lastHash = ""
            if (lastBoxes.isNotEmpty()) {
                lastBoxes = emptyList()
                lastBoxCount = 0
                hideOverlay()
                return 120L
            }
        }
        if (pkg.isNotBlank() && SmartCensorStore.denyPackages(ctx).contains(pkg)) {
            if (lastBoxes.isNotEmpty()) {
                lastBoxes = emptyList()
                lastBoxCount = 0
                hideOverlay()
            }
            return 500L
        }

        // If our overlay is currently covering the screen, avoid feedback-loop flicker:
        // keep it up while the user stays on the same screen, and briefly re-check when a window event happens
        // or after a hold period if full-screen covered.
        if (lastBoxes.isNotEmpty() && overlay?.isShowing == true && !testOverlayActive) {
            val now = SystemClock.elapsedRealtime()
            val windowChanged = SmartCensorAccessibilityService.lastWindowChangeAtMs > lastWindowEventSeenMs
            val isFullScreen = lastBoxes.any { it.left <= 0 && it.top <= 0 && it.right >= lastFrameW && it.bottom >= lastFrameH }
            if (windowChanged || (isFullScreen && now - overlayShownAtMs > 2500L)) {
                lastWindowEventSeenMs = SmartCensorAccessibilityService.lastWindowChangeAtMs
                // Briefly hide so the next captured frame sees the real underlying content.
                lastBoxes = emptyList()
                lastBoxCount = 0
                lastHash = ""
                hideOverlay()
                return 140L
            }
        }

        val frameResult = grabFrame()
        if (frameResult == null) {
            // Static screen on MediaProjection (no new surface frame): keep current overlay intact.
            return 350L
        }
        val frame = frameResult.first
        lastFrameSource = frameResult.second
        lastFrameSize = frame.width.toString() + "x" + frame.height.toString()
        lastFrameAtMs = SystemClock.elapsedRealtime()

        if (isMostlyBlack(frame)) {
            frame.recycle()
            if (lastBoxes.isNotEmpty()) {
                lastBoxes = emptyList()
                lastBoxCount = 0
                hideOverlay()
            }
            return 450L
        }

        val hash = frameHash(frame, if (overlay?.isShowing == true) lastBoxes else emptyList())
        val unchanged = (hash == lastHash && lastHash.isNotEmpty())
        if (unchanged) {
            frame.recycle()
            return 600L
        }

        // If partial boxes were showing and the uncovered screen changed (user scrolled),
        // hide the old boxes and re-scan a clean frame on the next tick.
        if (lastBoxes.isNotEmpty() && overlay?.isShowing == true && !testOverlayActive) {
            frame.recycle()
            lastBoxes = emptyList()
            lastBoxCount = 0
            lastHash = ""
            hideOverlay()
            return 140L
        }

        lastHash = hash
        val det = detector ?: run {
            frame.recycle()
            return 500L
        }
        val threshold = SmartCensorStore.threshold(ctx)
        val result = det.detect(frame, threshold)
        framesProcessed += 1
        lastInferMs = result.totalInferMs
        lastScores = result.summary()

        val boxes = result.boxes
        // Recompute hash excluding covered boxes so subsequent ticks on the same static screen match lastHash.
        if (boxes.isNotEmpty()) {
            lastHash = frameHash(frame, boxes)
        }
        val w = frame.width
        val h = frame.height
        frame.recycle()
        lastBoxes = boxes
        lastBoxCount = boxes.size
        lastFrameW = w
        lastFrameH = h

        if (boxes.isNotEmpty()) {
            detectionsCount += 1
            overlayShownAtMs = SystemClock.elapsedRealtime()
            lastWindowEventSeenMs = SmartCensorAccessibilityService.lastWindowChangeAtMs
            Log.i(TAG, "DETECTED (#" + detectionsCount + " frame=" + framesProcessed + " pkg=" + pkg + "): " + result.summary())
            main.post {
                if (!testOverlayActive) {
                    overlay?.show(boxes, w, h, "Smart censor")
                }
            }
        } else {
            if (framesProcessed == 1L || framesProcessed % 15L == 0L) {
                Log.i(TAG, "Scanned frame #" + framesProcessed + " (" + lastFrameSource + " " + lastFrameSize + " pkg=" + pkg + "): " + result.summary())
            }
            main.post {
                if (!testOverlayActive) {
                    overlay?.hide()
                }
            }
        }
        return 300L
    }

    private fun grabFrame(): Pair<Bitmap, String>? {
        val svc = SmartCensorCaptureService.instance
        if (svc != null && SmartCensorCaptureService.running) {
            svc.latestBitmap()?.let { return it to "projection" }
            // MediaProjection only produces a frame when the screen redraws. If we've already
            // scanned a frame recently, don't hammer accessibility screenshots on a static screen.
            if (lastFrameAtMs > 0L && SystemClock.elapsedRealtime() - lastFrameAtMs < 2500L) {
                return null
            }
        }
        val a11y = SmartCensorAccessibilityService.instance ?: return null
        val lock = Object()
        var out: Bitmap? = null
        var done = false
        a11y.captureFallback { bmp ->
            synchronized(lock) {
                out = bmp
                done = true
                lock.notifyAll()
            }
        }
        synchronized(lock) {
            if (!done) lock.wait(1200)
        }
        return out?.let { it to "accessibility" }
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

    private fun frameHash(bitmap: Bitmap, excludeBoxes: List<CensorBox>): String {
        val sample = Bitmap.createScaledBitmap(bitmap, 16, 16, true)
        val bytes = ByteArray(16 * 16 * 4)
        var i = 0
        val fw = bitmap.width.coerceAtLeast(1)
        val fh = bitmap.height.coerceAtLeast(1)
        for (y in 0 until 16) {
            val fy = (y * fh) / 16
            for (x in 0 until 16) {
                val fx = (x * fw) / 16
                val covered = excludeBoxes.any { fx >= it.left && fx <= it.right && fy >= it.top && fy <= it.bottom }
                if (covered) {
                    bytes[i++] = 0
                    bytes[i++] = 0
                    bytes[i++] = 0
                    bytes[i++] = 0
                } else {
                    val c = sample.getPixel(x, y)
                    bytes[i++] = ((c shr 16) and 0xFF).toByte()
                    bytes[i++] = ((c shr 8) and 0xFF).toByte()
                    bytes[i++] = (c and 0xFF).toByte()
                    bytes[i++] = ((c shr 24) and 0xFF).toByte()
                }
            }
        }
        sample.recycle()
        return MessageDigest.getInstance("MD5").digest(bytes).joinToString("") { "%02x".format(it) }
    }
}

