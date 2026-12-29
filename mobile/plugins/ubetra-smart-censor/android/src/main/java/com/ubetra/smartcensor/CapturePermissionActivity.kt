package com.ubetra.smartcensor

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.media.projection.MediaProjectionConfig
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Bundle
import android.util.Log

class CapturePermissionActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (savedInstanceState != null) {
            // Recreated after the consent dialog was already shown; don't ask twice.
            return
        }
        try {
            val mgr = getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
            // Android 14+: ask for the entire screen by default (single-app sharing also works,
            // the capture service resizes to the shared content).
            val intent = if (Build.VERSION.SDK_INT >= 34) {
                mgr.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay())
            } else {
                mgr.createScreenCaptureIntent()
            }
            startActivityForResult(intent, REQ)
        } catch (t: Throwable) {
            Log.e(TAG, "Could not open the screen capture consent", t)
            SmartCensorStore.setLastError(this, "Could not open screen capture: " + SmartCensorCaptureService.describe(t))
            finish()
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        try {
            if (requestCode == REQ) {
                if (resultCode == RESULT_OK && data != null) {
                    SmartCensorStore.setEnabled(this, true)
                    SmartCensorStore.setPaused(this, false)
                    SmartCensorStore.setLastError(this, "")
                    SmartCensorCaptureService.start(this, resultCode, data)
                } else {
                    SmartCensorStore.setLastError(this, "Screen capture was not allowed.")
                }
            }
        } catch (t: Throwable) {
            Log.e(TAG, "Screen capture consent handling failed", t)
            SmartCensorStore.setLastError(this, "Screen capture failed: " + SmartCensorCaptureService.describe(t))
        }
        finish()
    }

    companion object {
        private const val TAG = "UbetraSmartCensor"
        private const val REQ = 7711
        fun launch(context: Context) {
            try {
                val intent = Intent(context, CapturePermissionActivity::class.java)
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                context.startActivity(intent)
            } catch (t: Throwable) {
                Log.e(TAG, "Could not launch screen capture consent", t)
                SmartCensorStore.setLastError(context, "Could not open screen capture: " + SmartCensorCaptureService.describe(t))
            }
        }
    }
}

