package com.ubetra.smartcensor

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import com.getcapacitor.JSObject
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/**
 * Phone-wide Smart censor scan loop.
 *
 * Covers are full-width horizontal bands. Bands are sticky:
 *  - a band appears immediately when a tile is flagged;
 *  - the band area is masked out of later captures (our own cover would otherwise score "safe"),
 *    and a safe result never removes a band by itself;
 *  - a band is removed only when the content OUTSIDE the bands changed (scroll, navigation,
 *    new page) and stayed changed, and the band area was not flagged again for the hold time;
 *  - while a video plays in place (outside content keeps changing every scan) the band stays;
 *  - removal fades out over ~300 ms.
 */
object SmartCensorEngine {
    private const val TAG = "UbetraSmartCensor"
    private const val FADE_MS = 300L
    private const val SCAN_INTERVAL_MS = 380L
    private const val GRID_W = 12
    private const val GRID_H = 40
    private const val OUTSIDE_CHANGE_DIFF = 7f
    private const val BAND_CHANGE_DIFF = 10f
    private const val MOTION_DIFF = 4f
    private const val STABLE_DIFF = 3f
    private const val SCORE_DECAY = 0.85f

    private val main = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadExecutor()
    private val looping = AtomicBoolean(false)
    private var detector: NsfwTfliteDetector? = null
    private var overlay: SmartCensorOverlay? = null
    private var appContext: Context? = null
    private var testOverlayActive = false

    private class Band(var top: Int, var bottom: Int) {
        var score = 0f
        var blur: Bitmap? = null
        var outsideRef: FloatArray? = null
        var bandRef: FloatArray? = null
        var pendingOutside: FloatArray? = null
        var changeStartMs = 0L
        var lastMotionMs = 0L
        var fadeStartMs = 0L
        var loggedHold = false
    }

    private val bands = ArrayList<Band>()
    private var frameW = 1
    private var frameH = 1
    private var prevSample: FloatArray? = null
    private var lastScanSample: FloatArray? = null
    private var lastScrollSeenMs = 0L
    private var lastWindowSeenMs = 0L
    private var lastPackage = ""
    private var forceScan = false
    private var lastFrameAtMs = 0L
    private var peekActive = false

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
    @Volatile var bandEvents: String = ""
        private set

    fun overlayAttached(): Boolean = overlay?.isShowing == true
    fun overlayTypeName(): String = overlay?.activeTypeName ?: "none"
    fun activeBands(): Int = bands.size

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
        worker.execute { clearBands("stopped") }
        main.post { if (!testOverlayActive) overlay?.hide() }
    }

    fun hideOverlay() {
        worker.execute { clearBands("hidden") }
        main.post { if (!testOverlayActive) overlay?.hide() }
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
                shown = overlay?.showBands(
                    listOf(CoverBand(320, 760, 1f, null, "Smart censor overlay test")),
                    1080,
                    1920,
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
                overlay?.hide()
                worker.execute { render(SystemClock.elapsedRealtime()) }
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
            val started = SystemClock.elapsedRealtime()
            try {
                tick(ctx)
            } catch (t: Throwable) {
                Log.w(TAG, "Smart censor tick failed", t)
            }
            val spent = SystemClock.elapsedRealtime() - started
            val fading = bands.any { it.fadeStartMs != 0L }
            val target = if (fading) 60L else SCAN_INTERVAL_MS
            val sleepMs = (target - spent).coerceAtLeast(30L)
            try {
                Thread.sleep(sleepMs)
            } catch (_: InterruptedException) {
                break
            }
        }
    }

    private fun tick(ctx: Context) {
        val now = SystemClock.elapsedRealtime()
        if (!SmartCensorStore.enabled(ctx) || SmartCensorStore.paused(ctx)) {
            if (bands.isNotEmpty()) clearBands("disabled")
            return
        }
        val pkg = SmartCensorAccessibilityService.foregroundPackage
        if (pkg.isNotBlank() && SmartCensorStore.denyPackages(ctx).contains(pkg)) {
            if (bands.isNotEmpty()) clearBands("skipped app " + pkg)
            return
        }
        var navEvent = false
        if (pkg.isNotBlank() && pkg != lastPackage) {
            if (lastPackage.isNotEmpty()) navEvent = true
            lastPackage = pkg
        }
        val scrollAt = SmartCensorAccessibilityService.lastScrollAtMs
        val windowAt = SmartCensorAccessibilityService.lastWindowChangeAtMs
        val scrollEvent = scrollAt > lastScrollSeenMs
        val windowEvent = windowAt > lastWindowSeenMs
        lastScrollSeenMs = scrollAt
        lastWindowSeenMs = windowAt

        // Finish fades.
        val iter = bands.iterator()
        var fadeChanged = false
        while (iter.hasNext()) {
            val b = iter.next()
            if (b.fadeStartMs != 0L && now - b.fadeStartMs >= FADE_MS) {
                recycleBlur(b)
                iter.remove()
                fadeChanged = true
            }
        }
        if (fadeChanged) {
            lastBoxCount = bands.count { it.fadeStartMs == 0L }
            render(now)
        }

        val frameResult = grabFrame() ?: run {
            if (bands.any { it.fadeStartMs != 0L }) render(now)
            return
        }
        val frame = frameResult.first
        lastFrameSource = frameResult.second
        lastFrameSize = frame.width.toString() + "x" + frame.height.toString()
        lastFrameAtMs = now
        try {
            if (frame.width != frameW || frame.height != frameH) {
                if (bands.isNotEmpty()) clearBands("frame size changed")
                frameW = frame.width
                frameH = frame.height
                prevSample = null
                lastScanSample = null
            }
            if (isMostlyBlack(frame)) return

            val sample = sampleFrame(frame)
            val prev = prevSample
            val motion = if (prev != null) diffAll(prev, sample) else 999f
            prevSample = sample

            val visible = bands.filter { it.fadeStartMs == 0L }
            val unchanged = lastScanSample?.let { diffAll(it, sample) < 1.2f } ?: false
            val eventRescan = scrollEvent || windowEvent || navEvent || forceScan
            if (unchanged && !eventRescan && bands.none { it.fadeStartMs != 0L || it.changeStartMs != 0L }) {
                return
            }
            forceScan = false
            lastScanSample = sample

            val det = detector ?: return
            val threshold = SmartCensorStore.threshold(ctx)
            val masked = if (visible.isNotEmpty()) maskBands(frame, visible) else frame
            val result = try {
                det.detect(masked, threshold)
            } finally {
                if (masked !== frame) masked.recycle()
            }
            framesProcessed += 1
            lastInferMs = result.totalInferMs
            lastScores = result.summary()

            val pad = (frameH * SmartCensorStore.bandPadding(ctx) / 100f).toInt()
            // A tile is flagged only when most of it is the image, so the image often continues
            // into the neighbouring tile. Extend each band by half a tile.
            val extend = frameH / 6
            val detected = ArrayList<IntArray>()
            for (box in result.boxes) {
                detected.add(intArrayOf((box.top - pad - extend).coerceAtLeast(0), (box.bottom + pad + extend).coerceAtMost(frameH)))
            }
            if (SmartCensorStore.fullScreenWhenUnsure(ctx) && result.fullScores.hot) {
                detected.add(intArrayOf(0, frameH))
            }
            val mergedNew = mergeRanges(detected, (frameH * 0.03f).toInt())

            if (mergedNew.isNotEmpty()) detectionsCount += 1

            // Refresh or add bands.
            var added = false
            for (r in mergedNew) {
                val hits = bands.filter { overlaps(it.top, it.bottom, r[0], r[1]) }
                if (hits.isEmpty()) {
                    val nb = Band(r[0], r[1])
                    nb.score = 1f
                    nb.blur = makeBlur(frame, r[0], r[1])
                    bands.add(nb)
                    added = true
                    logEvent("BAND ON " + r[0] + "-" + r[1] + " " + result.summary())
                } else {
                    val first = hits[0]
                    val newTop = min(first.top, r[0])
                    val newBottom = max(first.bottom, r[1])
                    for (h in hits.drop(1)) {
                        first.top = min(first.top, h.top)
                        first.bottom = max(first.bottom, h.bottom)
                        recycleBlur(h)
                        bands.remove(h)
                    }
                    first.top = min(first.top, newTop)
                    first.bottom = max(first.bottom, newBottom)
                    first.score = 1f
                    if (first.fadeStartMs != 0L) {
                        first.fadeStartMs = 0L
                        logEvent("BAND FADE CANCELLED " + first.top + "-" + first.bottom)
                    }
                    // Flagged again: the content is still there, so restart any pending removal.
                    first.changeStartMs = 0L
                    first.pendingOutside = null
                    first.loggedHold = false
                }
            }
            if (added) {
                // Merge bands that now touch.
                mergeBands((frameH * 0.03f).toInt())
            }

            // Evaluate existing bands that were not flagged in this scan.
            for (b in bands) {
                b.score *= SCORE_DECAY
                val flaggedNow = mergedNew.any { overlaps(b.top, b.bottom, it[0], it[1]) }
                if (flaggedNow) continue
                if (b.outsideRef == null) {
                    b.outsideRef = sample.copyOf()
                    continue
                }
                val outsideDiff = diffOutside(b.outsideRef!!, sample, b)
                // Chrome often does not emit TYPE_VIEW_SCROLLED for page scrolls, so a settled
                // change in the content OUTSIDE the band also counts. Ongoing motion resets the
                // hold below, and a safe score never removes a band by itself.
                val outsideChanged = outsideDiff >= OUTSIDE_CHANGE_DIFF
                if (!outsideChanged && (b.changeStartMs != 0L || b.fadeStartMs != 0L)) {
                    b.changeStartMs = 0L
                    b.pendingOutside = null
                    b.loggedHold = false
                    if (b.fadeStartMs != 0L) {
                        b.fadeStartMs = 0L
                        logEvent("BAND FADE CANCELLED " + b.top + "-" + b.bottom)
                    }
                }
                if (outsideChanged && b.changeStartMs == 0L) {
                    b.changeStartMs = now
                    b.pendingOutside = sample.copyOf()
                    Log.i(TAG, "Band " + b.top + "-" + b.bottom + " outside content changed (outsideDiff=" + "%.1f".format(outsideDiff) + " scroll=" + scrollEvent + " nav=" + navEvent + " window=" + windowEvent + ")")
                }
                if (b.changeStartMs == 0L) {
                    // Keep the band while the surrounding page/video matches the scene it covered.
                    continue
                }
                val pending = b.pendingOutside
                if (pending != null && diffOutside(pending, sample, b) >= STABLE_DIFF) {
                    // Still scrolling: keep the band and keep waiting for the screen to settle.
                    b.pendingOutside = sample.copyOf()
                    b.changeStartMs = now
                    continue
                }
                val hold = SmartCensorStore.bandHoldMs(ctx).toLong()
                if (now - b.changeStartMs >= hold && b.fadeStartMs == 0L) {
                    b.fadeStartMs = now
                    logEvent("BAND FADE " + b.top + "-" + b.bottom + " after hold " + hold + "ms")
                }
            }
            // After a fade finishes, the next scan sees the uncovered content and re-covers it if still flagged.
            lastBoxCount = bands.count { it.fadeStartMs == 0L }
            render(now)
            if (mergedNew.isEmpty() && (framesProcessed == 1L || framesProcessed % 20L == 0L)) {
                Log.i(TAG, "Scanned frame #" + framesProcessed + " (" + lastFrameSource + " " + lastFrameSize + " pkg=" + pkg + ") bands=" + bands.size + ": " + result.summary())
            }
        } finally {
            frame.recycle()
        }
    }

    private fun logEvent(msg: String) {
        Log.i(TAG, msg)
        bandEvents = msg
    }

    private fun clearBands(reason: String) {
        if (bands.isEmpty()) return
        for (b in bands) recycleBlur(b)
        bands.clear()
        lastBoxCount = 0
        logEvent("BANDS CLEARED: " + reason)
        main.post { if (!testOverlayActive) overlay?.hide() }
    }

    private fun recycleBlur(b: Band) {
        try {
            b.blur?.recycle()
        } catch (_: Throwable) {
        }
        b.blur = null
    }

    private fun render(now: Long) {
        val snapshot = bands.map { b ->
            val alpha = if (b.fadeStartMs == 0L) 1f else (1f - (now - b.fadeStartMs).toFloat() / FADE_MS).coerceIn(0f, 1f)
            CoverBand(b.top, b.bottom, alpha, b.blur)
        }
        val w = frameW
        val h = frameH
        main.post {
            if (testOverlayActive) return@post
            if (snapshot.isEmpty()) overlay?.hide() else overlay?.showBands(snapshot, w, h)
        }
    }

    private fun overlaps(aTop: Int, aBottom: Int, bTop: Int, bBottom: Int): Boolean =
        aTop < bBottom && bTop < aBottom

    private fun mergeRanges(ranges: List<IntArray>, gap: Int): List<IntArray> {
        if (ranges.isEmpty()) return emptyList()
        val sorted = ranges.sortedBy { it[0] }
        val out = ArrayList<IntArray>()
        var cur = intArrayOf(sorted[0][0], sorted[0][1])
        for (r in sorted.drop(1)) {
            if (r[0] <= cur[1] + gap) {
                cur[1] = max(cur[1], r[1])
            } else {
                out.add(cur)
                cur = intArrayOf(r[0], r[1])
            }
        }
        out.add(cur)
        return out
    }

    private fun mergeBands(gap: Int) {
        bands.sortBy { it.top }
        var i = 0
        while (i < bands.size - 1) {
            val a = bands[i]
            val b = bands[i + 1]
            if (b.top <= a.bottom + gap) {
                a.bottom = max(a.bottom, b.bottom)
                a.score = max(a.score, b.score)
                recycleBlur(b)
                bands.removeAt(i + 1)
                a.outsideRef = null
            } else {
                i++
            }
        }
    }

    private fun maskBands(frame: Bitmap, visible: List<Band>): Bitmap {
        val copy = frame.copy(Bitmap.Config.ARGB_8888, true)
        val canvas = Canvas(copy)
        val paint = Paint().apply { color = Color.rgb(128, 128, 128) }
        for (b in visible) {
            canvas.drawRect(0f, b.top.toFloat(), copy.width.toFloat(), b.bottom.toFloat(), paint)
        }
        return copy
    }

    private fun makeBlur(frame: Bitmap, top: Int, bottom: Int): Bitmap? {
        return try {
            val t = top.coerceIn(0, frame.height - 1)
            val h = (bottom - t).coerceIn(1, frame.height - t)
            val crop = Bitmap.createBitmap(frame, 0, t, frame.width, h)
            val smallW = 24
            val smallH = max(2, h * smallW / frame.width.coerceAtLeast(1))
            val small = Bitmap.createScaledBitmap(crop, smallW, smallH, true)
            if (crop !== frame) crop.recycle()
            val midW = smallW * 3
            val midH = max(2, smallH * 3)
            val mid = Bitmap.createScaledBitmap(small, midW, midH, true)
            small.recycle()
            mid
        } catch (t: Throwable) {
            Log.w(TAG, "Blur snapshot failed", t)
            null
        }
    }

    /** Downsampled luminance grid GRID_W x GRID_H. */
    private fun sampleFrame(frame: Bitmap): FloatArray {
        val small = Bitmap.createScaledBitmap(frame, GRID_W, GRID_H, true)
        val px = IntArray(GRID_W * GRID_H)
        small.getPixels(px, 0, GRID_W, 0, 0, GRID_W, GRID_H)
        if (small !== frame) small.recycle()
        val out = FloatArray(px.size)
        for (i in px.indices) {
            val c = px[i]
            out[i] = (((c shr 16) and 0xFF) * 0.299f + ((c shr 8) and 0xFF) * 0.587f + (c and 0xFF) * 0.114f)
        }
        return out
    }

    private fun rowOf(y: Int): Int = (y * GRID_H / frameH.coerceAtLeast(1)).coerceIn(0, GRID_H - 1)

    private fun diffAll(a: FloatArray, b: FloatArray): Float {
        var sum = 0f
        for (i in a.indices) sum += abs(a[i] - b[i])
        return sum / a.size
    }

    private fun outsideSignature(sample: FloatArray, b: Band): FloatArray = sample.copyOf()

    private fun bandSignature(sample: FloatArray, b: Band): FloatArray = sample.copyOf()

    private fun diffOutside(ref: FloatArray, cur: FloatArray, b: Band): Float {
        val r0 = rowOf(b.top)
        val r1 = rowOf(b.bottom - 1)
        var sum = 0f
        var n = 0
        for (row in 0 until GRID_H) {
            if (row >= r0 - 1 && row <= r1 + 1) continue
            for (col in 0 until GRID_W) {
                val i = row * GRID_W + col
                sum += abs(ref[i] - cur[i])
                n++
            }
        }
        if (n == 0) {
            // Band covers (almost) the whole screen: compare the band edges only.
            return diffAll(ref, cur)
        }
        return sum / n
    }

    private fun diffBand(ref: FloatArray, cur: FloatArray, b: Band): Float {
        val r0 = rowOf(b.top)
        val r1 = rowOf(b.bottom - 1)
        var sum = 0f
        var n = 0
        for (row in r0..r1) {
            for (col in 0 until GRID_W) {
                val i = row * GRID_W + col
                sum += abs(ref[i] - cur[i])
                n++
            }
        }
        return if (n == 0) 0f else sum / n
    }

    private fun grabFrame(): Pair<Bitmap, String>? {
        val svc = SmartCensorCaptureService.instance
        if (svc != null && SmartCensorCaptureService.running) {
            svc.latestBitmap()?.let { return it to "projection" }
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
                val bl = c and 0xFF
                if (r + g + bl < 24) dark++
            }
        }
        sample.recycle()
        return dark > 130
    }
}

