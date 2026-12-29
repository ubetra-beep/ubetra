package com.ubetra.smartcensor

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.text.TextUtils
import androidx.core.app.NotificationManagerCompat
import com.getcapacitor.JSArray
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import com.getcapacitor.annotation.Permission
import com.getcapacitor.annotation.PermissionCallback

@CapacitorPlugin(
    name = "UbetraSmartCensor",
    permissions = [
        Permission(alias = "notifications", strings = [Manifest.permission.POST_NOTIFICATIONS]),
    ],
)
class UbetraSmartCensorPlugin : Plugin() {
    @PluginMethod
    fun status(call: PluginCall) {
        call.resolve(statusObject())
    }

    @PluginMethod
    fun configure(call: PluginCall) {
        val sensitivity = call.getInt("sensitivity") ?: SmartCensorStore.sensitivity(context)
        SmartCensorStore.setSensitivity(context, sensitivity)
        call.getInt("bandHoldMs")?.let { SmartCensorStore.setBandHoldMs(context, it) }
        call.getInt("bandPadding")?.let { SmartCensorStore.setBandPadding(context, it) }
        call.getBoolean("fullScreenWhenUnsure")?.let { SmartCensorStore.setFullScreenWhenUnsure(context, it) }
        val deny = call.getArray("denyPackages")
        if (deny != null) {
            val list = mutableListOf<String>()
            for (i in 0 until deny.length()) {
                list.add(deny.getString(i) ?: "")
            }
            SmartCensorStore.setDenyPackages(context, list)
        }
        call.resolve(statusObject())
    }

    @PluginMethod
    fun start(call: PluginCall) {
        SmartCensorStore.setEnabled(context, true)
        SmartCensorStore.setPaused(context, false)
        if (!accessibilityEnabled()) {
            call.resolve(statusObject().put("reason", "Turn on UBETRA Smart censor in Accessibility"))
            return
        }
        if (!SmartCensorCaptureService.running) {
            CapturePermissionActivity.launch(context)
        } else {
            SmartCensorCaptureService.startWithoutProjection(context)
        }
        SmartCensorEngine.ensureRunning(context)
        call.resolve(statusObject())
    }

    @PluginMethod
    fun stop(call: PluginCall) {
        SmartCensorStore.setEnabled(context, false)
        SmartCensorEngine.stopLoop()
        context.stopService(Intent(context, SmartCensorCaptureService::class.java))
        call.resolve(statusObject())
    }

    @PluginMethod
    fun pause(call: PluginCall) {
        SmartCensorStore.setPaused(context, true)
        SmartCensorEngine.hideOverlay()
        call.resolve(statusObject())
    }

    @PluginMethod
    fun resume(call: PluginCall) {
        SmartCensorStore.setPaused(context, false)
        SmartCensorEngine.ensureRunning(context)
        call.resolve(statusObject())
    }

    @PluginMethod
    fun requestCapture(call: PluginCall) {
        CapturePermissionActivity.launch(context)
        call.resolve(statusObject())
    }

    @PluginMethod
    fun testCensor(call: PluginCall) {
        Thread {
            try {
                val res = SmartCensorEngine.runSelfTest(context)
                call.resolve(res)
            } catch (t: Throwable) {
                call.resolve(JSObject().put("ok", false).put("error", SmartCensorCaptureService.describe(t)))
            }
        }.start()
    }

    @PluginMethod
    fun requestNotifications(call: PluginCall) {
        if (Build.VERSION.SDK_INT >= 33) {
            requestPermissionForAlias("notifications", call, "afterNotify")
        } else {
            call.resolve(statusObject())
        }
    }

    @PermissionCallback
    fun afterNotify(call: PluginCall) {
        call.resolve(statusObject())
    }

    @PluginMethod
    fun openAccessibilitySettings(call: PluginCall) {
        val intent = Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(intent)
        call.resolve(statusObject())
    }

    @PluginMethod
    fun openOverlaySettings(call: PluginCall) {
        val intent = Intent(
            Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
            Uri.parse("package:${context.packageName}"),
        )
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(intent)
        call.resolve(statusObject())
    }

    private fun statusObject(): JSObject {
        val enabled = SmartCensorStore.enabled(context)
        val paused = SmartCensorStore.paused(context)
        val accessibility = accessibilityEnabled()
        val capture = SmartCensorCaptureService.running
        val overlay = Settings.canDrawOverlays(context)
        val notifications = NotificationManagerCompat.from(context).areNotificationsEnabled()
        val running = enabled && !paused && accessibility && (capture || Build.VERSION.SDK_INT >= 30)
        val lastError = SmartCensorStore.lastError(context)
        val reason = if (lastError.isNotBlank() && enabled) lastError else when {
            !enabled -> "Off"
            paused -> "Paused"
            !notifications -> "Allow notifications"
            !accessibility -> "Turn on UBETRA Smart censor in Accessibility"
            !capture && Build.VERSION.SDK_INT < 30 -> "Allow screen capture"
            !capture -> "Screen capture is off; using slower accessibility screenshots"
            else -> "Watching this phone on-device"
        }
        val deny = JSArray()
        SmartCensorStore.denyPackages(context).forEach { deny.put(it) }
        return JSObject()
            .put("enabled", enabled)
            .put("paused", paused)
            .put("running", running)
            .put("accessibility", accessibility)
            .put("capture", capture)
            .put("overlay", overlay)
            .put("notifications", notifications)
            .put("sensitivity", SmartCensorStore.sensitivity(context))
            .put("bandHoldMs", SmartCensorStore.bandHoldMs(context))
            .put("bandPadding", SmartCensorStore.bandPadding(context))
            .put("fullScreenWhenUnsure", SmartCensorStore.fullScreenWhenUnsure(context))
            .put("activeBands", SmartCensorEngine.activeBands())
            .put("denyPackages", deny)
            .put("reason", reason)
            .put("lastError", lastError)
            .put("modelLoaded", SmartCensorEngine.modelLoaded)
            .put("framesProcessed", SmartCensorEngine.framesProcessed)
            .put("detectionsCount", SmartCensorEngine.detectionsCount)
            .put("lastScores", SmartCensorEngine.lastScores)
            .put("lastFrameSource", SmartCensorEngine.lastFrameSource)
            .put("lastFrameSize", SmartCensorEngine.lastFrameSize)
            .put("lastBoxCount", SmartCensorEngine.lastBoxCount)
            .put("overlayAttached", SmartCensorEngine.overlayAttached())
            .put("overlayType", SmartCensorEngine.overlayTypeName())
    }

    private fun accessibilityEnabled(): Boolean {
        if (SmartCensorAccessibilityService.instance != null) return true
        val expected = "${context.packageName}/${SmartCensorAccessibilityService::class.java.name}"
        val enabled = Settings.Secure.getString(
            context.contentResolver,
            Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES,
        ) ?: return false
        val splitter = TextUtils.SimpleStringSplitter(':')
        splitter.setString(enabled)
        while (splitter.hasNext()) {
            if (splitter.next().equals(expected, ignoreCase = true)) return true
        }
        return false
    }
}
