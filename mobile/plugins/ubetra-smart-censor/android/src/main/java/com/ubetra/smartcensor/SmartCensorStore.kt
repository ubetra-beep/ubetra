package com.ubetra.smartcensor

import android.content.Context

object SmartCensorStore {
    private const val PREFS = "ubetra_smart_censor"

    private fun prefs(ctx: Context) = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun enabled(ctx: Context) = prefs(ctx).getBoolean("enabled", false)
    fun setEnabled(ctx: Context, value: Boolean) = prefs(ctx).edit().putBoolean("enabled", value).apply()

    fun paused(ctx: Context) = prefs(ctx).getBoolean("paused", false)
    fun setPaused(ctx: Context, value: Boolean) = prefs(ctx).edit().putBoolean("paused", value).apply()

    fun sensitivity(ctx: Context) = prefs(ctx).getInt("sensitivity", 6).coerceIn(1, 10)
    fun setSensitivity(ctx: Context, value: Int) = prefs(ctx).edit().putInt("sensitivity", value.coerceIn(1, 10)).apply()

    fun denyPackages(ctx: Context): Set<String> =
        prefs(ctx).getStringSet("deny", emptySet())?.toSet() ?: emptySet()

    fun setDenyPackages(ctx: Context, packages: Collection<String>) {
        prefs(ctx).edit().putStringSet("deny", packages.map { it.trim() }.filter { it.isNotEmpty() }.toSet()).apply()
    }

    fun bandHoldMs(ctx: Context) = prefs(ctx).getInt("bandHoldMs", 1500).coerceIn(300, 10000)
    fun setBandHoldMs(ctx: Context, value: Int) = prefs(ctx).edit().putInt("bandHoldMs", value.coerceIn(300, 10000)).apply()

    /** Band padding as a percent of screen height, added above and below detected tiles. */
    fun bandPadding(ctx: Context) = prefs(ctx).getInt("bandPadding", 4).coerceIn(0, 25)
    fun setBandPadding(ctx: Context, value: Int) = prefs(ctx).edit().putInt("bandPadding", value.coerceIn(0, 25)).apply()

    fun fullScreenWhenUnsure(ctx: Context) = prefs(ctx).getBoolean("fullScreenWhenUnsure", false)
    fun setFullScreenWhenUnsure(ctx: Context, value: Boolean) = prefs(ctx).edit().putBoolean("fullScreenWhenUnsure", value).apply()

    fun lastError(ctx: Context): String = prefs(ctx).getString("lastError", "") ?: ""
    fun setLastError(ctx: Context, value: String) = prefs(ctx).edit().putString("lastError", value).apply()

    fun threshold(ctx: Context): Float {
        // 1 = strict/low coverage, 10 = more sensitive. Maps to 0.72 .. 0.32
        val s = sensitivity(ctx)
        return 0.72f - ((s - 1) / 9f) * 0.40f
    }
}
