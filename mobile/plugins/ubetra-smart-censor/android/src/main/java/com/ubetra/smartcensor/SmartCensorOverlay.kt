package com.ubetra.smartcensor

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.PixelFormat
import android.graphics.Rect
import android.graphics.RectF
import android.os.Build
import android.provider.Settings
import android.util.Log
import android.view.Gravity
import android.view.View
import android.view.WindowManager

/** A full-width horizontal cover band, in captured-frame coordinates. */
class CoverBand(
    val top: Int,
    val bottom: Int,
    val alpha: Float,
    val blur: Bitmap?,
    val label: String? = null,
)

class SmartCensorOverlay(private val context: Context) {
    private var activeWindowManager: WindowManager? = null
    private var view: CoverView? = null

    @Volatile var isShowing: Boolean = false
        private set

    @Volatile var activeTypeName: String = "none"
        private set

    /** Backwards-compatible helper used by the self test: boxes become full-width bands. */
    fun show(
        boxes: List<CensorBox>,
        frameWidth: Int,
        frameHeight: Int,
        bannerText: String? = null,
    ): Boolean {
        val bands = boxes.map { CoverBand(it.top, it.bottom, 1f, null, bannerText) }
        return showBands(bands, frameWidth, frameHeight)
    }

    fun showBands(bands: List<CoverBand>, frameWidth: Int, frameHeight: Int): Boolean {
        if (bands.isEmpty()) {
            hide()
            return true
        }
        val current = view
        if (current != null && isShowing) {
            current.setBands(bands, frameWidth, frameHeight)
            return true
        }
        // TYPE_ACCESSIBILITY_OVERLAY needs the AccessibilityService's own WindowManager.
        val a11y = SmartCensorAccessibilityService.instance
        if (a11y != null) {
            try {
                val a11yWm = a11y.getSystemService(Context.WINDOW_SERVICE) as WindowManager
                val created = CoverView(a11y)
                created.setBands(bands, frameWidth, frameHeight)
                a11yWm.addView(created, buildParams(WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY))
                activeWindowManager = a11yWm
                view = created
                isShowing = true
                activeTypeName = "accessibility"
                Log.i(TAG, "Overlay attached via TYPE_ACCESSIBILITY_OVERLAY (bands=" + bands.size + ")")
                return true
            } catch (t: Throwable) {
                Log.w(TAG, "TYPE_ACCESSIBILITY_OVERLAY addView failed, trying fallback", t)
            }
        }
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M || Settings.canDrawOverlays(context)) {
            try {
                val appWm = context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
                val created = CoverView(context)
                created.setBands(bands, frameWidth, frameHeight)
                val type = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
                } else {
                    @Suppress("DEPRECATION")
                    WindowManager.LayoutParams.TYPE_PHONE
                }
                appWm.addView(created, buildParams(type))
                activeWindowManager = appWm
                view = created
                isShowing = true
                activeTypeName = "app_overlay"
                Log.i(TAG, "Overlay attached via TYPE_APPLICATION_OVERLAY (bands=" + bands.size + ")")
                return true
            } catch (t: Throwable) {
                Log.e(TAG, "TYPE_APPLICATION_OVERLAY addView failed", t)
                SmartCensorStore.setLastError(context, "Could not show censor overlay: " + SmartCensorCaptureService.describe(t))
            }
        } else {
            val msg = if (a11y == null) {
                "Overlay unavailable: turn on Accessibility or Display over other apps"
            } else {
                "Overlay unavailable: allow Display over other apps"
            }
            Log.w(TAG, msg)
            SmartCensorStore.setLastError(context, msg)
        }
        view = null
        activeWindowManager = null
        isShowing = false
        activeTypeName = "none"
        return false
    }

    fun hide() {
        val current = view ?: return
        val wm = activeWindowManager
        view = null
        activeWindowManager = null
        isShowing = false
        activeTypeName = "none"
        try {
            wm?.removeViewImmediate(current)
        } catch (_: Throwable) {
            try {
                wm?.removeView(current)
            } catch (_: Throwable) {
            }
        }
    }

    private fun buildParams(type: Int): WindowManager.LayoutParams {
        // No FLAG_SECURE: on Android 14+ it can black out the whole MediaProjection capture.
        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.MATCH_PARENT,
            type,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                or WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN
                or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT,
        )
        params.gravity = Gravity.TOP or Gravity.START
        if (Build.VERSION.SDK_INT >= 28) {
            params.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
        }
        return params
    }

    companion object {
        private const val TAG = "UbetraSmartCensor"
    }

    private class CoverView(context: Context) : View(context) {
        private var bands: List<CoverBand> = emptyList()
        private var frameWidth = 1
        private var frameHeight = 1
        private val bitmapPaint = Paint(Paint.FILTER_BITMAP_FLAG)
        private val scrim = Paint().apply { color = Color.argb(150, 14, 10, 16) }
        private val fill = Paint().apply { color = Color.argb(255, 22, 16, 24) }
        private val frost = Paint().apply { color = Color.argb(40, 255, 255, 255) }
        private val edge = Paint().apply { color = Color.argb(200, 186, 104, 200) }
        private val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.WHITE
            textSize = 42f
            textAlign = Paint.Align.CENTER
        }

        init {
            // Draw into the physical display area so bands line up with captured pixels.
            @Suppress("DEPRECATION")
            systemUiVisibility = SYSTEM_UI_FLAG_LAYOUT_STABLE or SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
        }

        fun setBands(next: List<CoverBand>, width: Int, height: Int) {
            bands = next
            frameWidth = width.coerceAtLeast(1)
            frameHeight = height.coerceAtLeast(1)
            postInvalidate()
        }

        override fun onDraw(canvas: Canvas) {
            super.onDraw(canvas)
            if (bands.isEmpty()) return
            val vw = this.width.toFloat()
            val vh = this.height.toFloat()
            val sy = vh / frameHeight.toFloat()
            for (band in bands) {
                val t = (band.top * sy).coerceIn(0f, vh)
                val b = (band.bottom * sy).coerceIn(0f, vh)
                if (b <= t) continue
                val a = (band.alpha.coerceIn(0f, 1f) * 255f).toInt()
                if (a <= 0) continue
                val layer = canvas.saveLayerAlpha(0f, t, vw, b, a)
                val blur = band.blur
                if (blur != null && !blur.isRecycled) {
                    canvas.drawBitmap(blur, Rect(0, 0, blur.width, blur.height), RectF(0f, t, vw, b), bitmapPaint)
                    canvas.drawRect(0f, t, vw, b, scrim)
                } else {
                    canvas.drawRect(0f, t, vw, b, fill)
                    canvas.drawRect(0f, t, vw, b, frost)
                }
                canvas.drawRect(0f, t, vw, t + 3f, edge)
                canvas.drawRect(0f, b - 3f, vw, b, edge)
                val label = band.label
                if (!label.isNullOrBlank()) {
                    canvas.drawText(label, vw / 2f, (t + b) / 2f + 14f, textPaint)
                }
                canvas.restoreToCount(layer)
            }
        }
    }
}

