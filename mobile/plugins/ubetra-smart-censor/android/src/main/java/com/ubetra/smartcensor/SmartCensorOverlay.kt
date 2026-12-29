package com.ubetra.smartcensor

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.PixelFormat
import android.os.Build
import android.provider.Settings
import android.util.Log
import android.view.Gravity
import android.view.View
import android.view.WindowManager

class SmartCensorOverlay(private val context: Context) {
    private var activeWindowManager: WindowManager? = null
    private var view: CoverView? = null

    @Volatile var isShowing: Boolean = false
        private set

    @Volatile var activeTypeName: String = "none"
        private set

    fun show(
        boxes: List<CensorBox>,
        frameWidth: Int,
        frameHeight: Int,
        bannerText: String? = null,
    ): Boolean {
        val current = view
        if (current != null && isShowing) {
            current.setBoxes(boxes, frameWidth, frameHeight, bannerText)
            return true
        }
        // Try TYPE_ACCESSIBILITY_OVERLAY using the AccessibilityService's own WindowManager first.
        // Using applicationContext's WindowManager with TYPE_ACCESSIBILITY_OVERLAY throws BadTokenException.
        val a11y = SmartCensorAccessibilityService.instance
        if (a11y != null) {
            try {
                val a11yWm = a11y.getSystemService(Context.WINDOW_SERVICE) as WindowManager
                val created = CoverView(a11y)
                created.setBoxes(boxes, frameWidth, frameHeight, bannerText)
                val params = buildParams(WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY)
                a11yWm.addView(created, params)
                activeWindowManager = a11yWm
                view = created
                isShowing = true
                activeTypeName = "accessibility"
                Log.i(TAG, "Overlay attached via TYPE_ACCESSIBILITY_OVERLAY (boxes=" + boxes.size + ")")
                return true
            } catch (t: Throwable) {
                Log.w(TAG, "TYPE_ACCESSIBILITY_OVERLAY addView failed, trying fallback", t)
            }
        }
        // Fallback: TYPE_APPLICATION_OVERLAY if Display over other apps is granted.
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M || Settings.canDrawOverlays(context)) {
            try {
                val appWm = context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
                val created = CoverView(context)
                created.setBoxes(boxes, frameWidth, frameHeight, bannerText)
                val type = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
                } else {
                    @Suppress("DEPRECATION")
                    WindowManager.LayoutParams.TYPE_PHONE
                }
                val params = buildParams(type)
                appWm.addView(created, params)
                activeWindowManager = appWm
                view = created
                isShowing = true
                activeTypeName = "app_overlay"
                Log.i(TAG, "Overlay attached via TYPE_APPLICATION_OVERLAY (boxes=" + boxes.size + ")")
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
        // Do NOT set FLAG_SECURE on a MATCH_PARENT overlay: on Android 14+ that causes
        // MediaProjection to black out the entire captured frame.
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
        return params
    }

    companion object {
        private const val TAG = "UbetraSmartCensor"
    }

    private class CoverView(context: Context) : View(context) {
        private var boxes: List<CensorBox> = emptyList()
        private var frameWidth = 1
        private var frameHeight = 1
        private var bannerText: String? = null
        private val fill = Paint().apply { color = Color.argb(242, 16, 10, 18) }
        private val frost = Paint().apply { color = Color.argb(55, 255, 255, 255) }
        private val border = Paint().apply {
            color = Color.argb(180, 186, 104, 200)
            style = Paint.Style.STROKE
            strokeWidth = 4f
        }
        private val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.WHITE
            textSize = 42f
            textAlign = Paint.Align.CENTER
        }

        fun setBoxes(next: List<CensorBox>, width: Int, height: Int, label: String?) {
            boxes = next
            frameWidth = width.coerceAtLeast(1)
            frameHeight = height.coerceAtLeast(1)
            bannerText = label
            postInvalidate()
        }

        override fun onDraw(canvas: Canvas) {
            super.onDraw(canvas)
            if (boxes.isEmpty()) return
            val sx = this.width / frameWidth.toFloat()
            val sy = this.height / frameHeight.toFloat()
            for (box in boxes) {
                val l = box.left * sx
                val t = box.top * sy
                val r = box.right * sx
                val b = box.bottom * sy
                canvas.drawRect(l, t, r, b, fill)
                canvas.drawRect(l, t, r, b, frost)
                canvas.drawRect(l, t, r, b, border)
                val label = bannerText
                if (!label.isNullOrBlank()) {
                    canvas.drawText(label, (l + r) / 2f, (t + b) / 2f + 14f, textPaint)
                }
            }
        }
    }
}

