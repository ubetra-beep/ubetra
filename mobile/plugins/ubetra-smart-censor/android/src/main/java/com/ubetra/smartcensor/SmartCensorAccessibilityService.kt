package com.ubetra.smartcensor

import android.accessibilityservice.AccessibilityService
import android.graphics.Bitmap
import android.os.Build
import android.util.Log
import android.view.Display
import android.view.accessibility.AccessibilityEvent
import java.util.concurrent.Executors

class SmartCensorAccessibilityService : AccessibilityService() {
    companion object {
        private const val TAG = "UbetraSmartCensor"
        @Volatile
        var instance: SmartCensorAccessibilityService? = null
        @Volatile
        var foregroundPackage: String = ""
        @Volatile
        var lastWindowChangeAtMs: Long = 0L
        @Volatile
        var lastScrollAtMs: Long = 0L
    }

    private val shotExecutor = Executors.newSingleThreadExecutor()

    override fun onServiceConnected() {
        try {
            super.onServiceConnected()
        } catch (t: Throwable) {
            Log.w(TAG, "Accessibility super.onServiceConnected failed", t)
        }
        instance = this
        try {
            SmartCensorEngine.ensureRunning(this)
        } catch (t: Throwable) {
            Log.e(TAG, "Could not start Smart censor from accessibility service", t)
        }
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        try {
            if (event == null) return
            val pkg = event.packageName?.toString().orEmpty()
            if (event.eventType == AccessibilityEvent.TYPE_VIEW_SCROLLED) {
                val sp = event.packageName?.toString().orEmpty()
                if (sp != "com.android.systemui") lastScrollAtMs = android.os.SystemClock.elapsedRealtime()
                return
            }
            // Ignore window-list changes caused by our own overlay attaching/detaching or SystemUI chrome.
            if (event.eventType == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED && pkg.isNotBlank() && pkg != "com.android.systemui") {
                // Adding our own TYPE_ACCESSIBILITY_OVERLAY fires TYPE_WINDOW_STATE_CHANGED for our package.
                if (pkg == packageName && SmartCensorEngine.overlayAttached()) return
                val changed = pkg != foregroundPackage
                foregroundPackage = pkg
                if (changed) {
                    lastWindowChangeAtMs = android.os.SystemClock.elapsedRealtime()
                }
            }
        } catch (t: Throwable) {
            Log.w(TAG, "Accessibility event failed", t)
        }
    }

    override fun onInterrupt() {}

    override fun onDestroy() {
        if (instance === this) instance = null
        try {
            shotExecutor.shutdownNow()
        } catch (_: Throwable) {
        }
        super.onDestroy()
    }

    /** Fallback capture when MediaProjection is not running. Never throws. */
    fun captureFallback(callback: (Bitmap?) -> Unit) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
            callback(null)
            return
        }
        try {
            takeScreenshot(Display.DEFAULT_DISPLAY, shotExecutor, object : TakeScreenshotCallback {
                override fun onSuccess(screenshot: ScreenshotResult) {
                    var bitmap: Bitmap? = null
                    try {
                        val hardware = screenshot.hardwareBuffer
                        val colorSpace = screenshot.colorSpace
                        bitmap = Bitmap.wrapHardwareBuffer(hardware, colorSpace)?.copy(Bitmap.Config.ARGB_8888, false)
                        hardware.close()
                    } catch (t: Throwable) {
                        Log.w(TAG, "Screenshot conversion failed", t)
                        bitmap = null
                    }
                    try {
                        callback(bitmap)
                    } catch (_: Throwable) {
                    }
                }

                override fun onFailure(errorCode: Int) {
                    try {
                        callback(null)
                    } catch (_: Throwable) {
                    }
                }
            })
        } catch (t: Throwable) {
            Log.w(TAG, "Accessibility screenshot failed", t)
            try {
                callback(null)
            } catch (_: Throwable) {
            }
        }
    }
}

