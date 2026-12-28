package com.ubetra.smartcensor

import android.accessibilityservice.AccessibilityService
import android.graphics.Bitmap
import android.os.Build
import android.view.Display
import android.view.accessibility.AccessibilityEvent
import java.util.concurrent.Executors

class SmartCensorAccessibilityService : AccessibilityService() {
    companion object {
        @Volatile
        var instance: SmartCensorAccessibilityService? = null
        @Volatile
        var foregroundPackage: String = ""
    }

    private val shotExecutor = Executors.newSingleThreadExecutor()

    override fun onServiceConnected() {
        instance = this
        SmartCensorEngine.ensureRunning(this)
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        val pkg = event?.packageName?.toString().orEmpty()
        if (pkg.isNotBlank()) foregroundPackage = pkg
    }

    override fun onInterrupt() {}

    override fun onDestroy() {
        if (instance === this) instance = null
        super.onDestroy()
    }

    fun captureFallback(callback: (Bitmap?) -> Unit) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
            callback(null)
            return
        }
        takeScreenshot(Display.DEFAULT_DISPLAY, shotExecutor, object : TakeScreenshotCallback {
            override fun onSuccess(screenshot: ScreenshotResult) {
                val hardware = screenshot.hardwareBuffer
                val colorSpace = screenshot.colorSpace
                val bitmap = Bitmap.wrapHardwareBuffer(hardware, colorSpace)?.copy(Bitmap.Config.ARGB_8888, false)
                hardware.close()
                callback(bitmap)
            }

            override fun onFailure(errorCode: Int) {
                callback(null)
            }
        })
    }
}
