package com.ubetra.smartcensor

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.PixelFormat
import android.os.Build
import android.view.Gravity
import android.view.View
import android.view.WindowManager

class SmartCensorOverlay(private val context: Context) {
    private val windowManager = context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
    private var view: CoverView? = null

    fun show(boxes: List<CensorBox>, frameWidth: Int, frameHeight: Int) {
        try {
            showInternal(boxes, frameWidth, frameHeight)
        } catch (t: Throwable) {
            // Missing overlay permission or a dead accessibility window must not crash the app.
            android.util.Log.w("UbetraSmartCensor", "Could not show censor overlay", t)
            view = null
        }
    }

    private fun showInternal(boxes: List<CensorBox>, frameWidth: Int, frameHeight: Int) {
        val cover = view ?: CoverView(context).also { created ->
            val type = overlayType()
            val params = WindowManager.LayoutParams(
                WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.MATCH_PARENT,
                type,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                    or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                    or WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN
                    or WindowManager.LayoutParams.FLAG_SECURE,
                PixelFormat.TRANSLUCENT,
            )
            params.gravity = Gravity.TOP or Gravity.START
            windowManager.addView(created, params)
            view = created
        }
        cover.setBoxes(boxes, frameWidth, frameHeight)
    }

    fun hide() {
        val current = view ?: return
        try {
            windowManager.removeView(current)
        } catch (_: Exception) {
        }
        view = null
    }

    private fun overlayType(): Int {
        if (SmartCensorAccessibilityService.instance != null) {
            return WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY
        }
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        } else {
            @Suppress("DEPRECATION")
            WindowManager.LayoutParams.TYPE_PHONE
        }
    }

    private class CoverView(context: Context) : View(context) {
        private var boxes: List<CensorBox> = emptyList()
        private var frameWidth = 1
        private var frameHeight = 1
        private val fill = Paint().apply { color = Color.argb(230, 12, 8, 10) }
        private val frost = Paint().apply { color = Color.argb(90, 255, 255, 255) }

        fun setBoxes(next: List<CensorBox>, width: Int, height: Int) {
            boxes = next
            frameWidth = width.coerceAtLeast(1)
            frameHeight = height.coerceAtLeast(1)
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
            }
        }
    }
}
