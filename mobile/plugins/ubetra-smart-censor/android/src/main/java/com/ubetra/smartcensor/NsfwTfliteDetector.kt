package com.ubetra.smartcensor

import android.content.Context
import android.graphics.Bitmap
import android.os.SystemClock
import android.util.Log
import org.tensorflow.lite.Interpreter
import java.io.FileInputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.MappedByteBuffer
import java.nio.channels.FileChannel

data class CensorBox(val left: Int, val top: Int, val right: Int, val bottom: Int)

data class ScoreResult(
    val drawings: Float,
    val hentai: Float,
    val neutral: Float,
    val porn: Float,
    val sexy: Float,
    val hot: Boolean,
    val inferMs: Long,
) {
    fun summary(): String =
        "porn=%.2f sexy=%.2f hentai=%.2f neutral=%.2f drawings=%.2f (%dms)".format(
            porn, sexy, hentai, neutral, drawings, inferMs
        )
}

data class DetectionResult(
    val boxes: List<CensorBox>,
    val fullScores: ScoreResult,
    val maxPorn: Float,
    val maxSexy: Float,
    val maxHentai: Float,
    val totalInferMs: Long,
) {
    fun summary(): String =
        "max[porn=%.2f sexy=%.2f hentai=%.2f] full[neutral=%.2f] boxes=%d (%dms)".format(
            maxPorn, maxSexy, maxHentai, fullScores.neutral, boxes.size, totalInferMs
        )
}

class NsfwTfliteDetector(context: Context) {
    private val interpreter: Interpreter
    private val labels: List<String>
    private val input = ByteBuffer.allocateDirect(1 * 224 * 224 * 3 * 4).order(ByteOrder.nativeOrder())
    private val output = Array(1) { FloatArray(5) }
    private val lock = Any()

    init {
        val opts = Interpreter.Options().apply { setNumThreads(2) }
        interpreter = Interpreter(loadModel(context, "nsfw_mobilenet.tflite"), opts)
        labels = context.assets.open("nsfw_labels.txt").bufferedReader().readLines().map { it.trim() }.filter { it.isNotEmpty() }
        val inT = interpreter.getInputTensor(0)
        val outT = interpreter.getOutputTensor(0)
        Log.i(
            TAG,
            "Loaded TFLite model: in=" + inT.shape().contentToString() + "/" + inT.dataType()
                + " out=" + outT.shape().contentToString() + "/" + outT.dataType()
                + " labels=" + labels.joinToString(",")
        )
    }

    fun classifySingle(frame: Bitmap, threshold: Float): ScoreResult = synchronized(lock) {
        scoreBitmap(frame, threshold)
    }

    fun detect(frame: Bitmap, threshold: Float): DetectionResult = synchronized(lock) {
        val started = SystemClock.elapsedRealtime()
        val full = scoreBitmap(frame, threshold)
        var maxPorn = full.porn
        var maxSexy = full.sexy
        var maxHentai = full.hentai

        val boxes = mutableListOf<CensorBox>()
        // 2x3 grid keeps each tile close to square (matching 224x224 MobileNetV2 input)
        // and runs 7 total passes instead of 14.
        val cols = 2
        val rows = 3
        val tileW = (frame.width / cols).coerceAtLeast(1)
        val tileH = (frame.height / rows).coerceAtLeast(1)
        for (row in 0 until rows) {
            for (col in 0 until cols) {
                val left = col * tileW
                val top = row * tileH
                val right = if (col == cols - 1) frame.width else left + tileW
                val bottom = if (row == rows - 1) frame.height else top + tileH
                val tile = Bitmap.createBitmap(
                    frame,
                    left,
                    top,
                    (right - left).coerceAtLeast(1),
                    (bottom - top).coerceAtLeast(1),
                )
                val s = scoreBitmap(tile, threshold)
                tile.recycle()
                if (s.porn > maxPorn) maxPorn = s.porn
                if (s.sexy > maxSexy) maxSexy = s.sexy
                if (s.hentai > maxHentai) maxHentai = s.hentai
                if (s.hot) boxes.add(CensorBox(left, top, right, bottom))
            }
        }
        if (boxes.isEmpty() && full.hot) {
            boxes.add(CensorBox(0, 0, frame.width, frame.height))
        }
        val elapsed = SystemClock.elapsedRealtime() - started
        DetectionResult(
            boxes = boxes,
            fullScores = full,
            maxPorn = maxPorn,
            maxSexy = maxSexy,
            maxHentai = maxHentai,
            totalInferMs = elapsed,
        )
    }

    private fun scoreBitmap(src: Bitmap, threshold: Float): ScoreResult {
        val t0 = SystemClock.elapsedRealtime()
        val scaled = Bitmap.createScaledBitmap(src, 224, 224, true)
        input.rewind()
        val pixels = IntArray(224 * 224)
        scaled.getPixels(pixels, 0, 224, 0, 0, 224, 224)
        if (scaled !== src) scaled.recycle()
        for (pixel in pixels) {
            input.putFloat(((pixel shr 16) and 0xFF) / 255f)
            input.putFloat(((pixel shr 8) and 0xFF) / 255f)
            input.putFloat((pixel and 0xFF) / 255f)
        }
        interpreter.run(input, output)
        val scores = output[0]
        var drawings = 0f
        var hentai = 0f
        var neutral = 0f
        var porn = 0f
        var sexy = 0f
        labels.forEachIndexed { i, label ->
            val score = scores.getOrElse(i) { 0f }
            when (label.lowercase()) {
                "drawings" -> drawings = score
                "hentai" -> hentai = score
                "neutral" -> neutral = score
                "porn" -> porn = score
                "sexy" -> sexy = score
            }
        }
        val hot = porn >= threshold || hentai >= threshold || sexy >= (threshold + 0.08f).coerceAtMost(0.92f)
        return ScoreResult(
            drawings = drawings,
            hentai = hentai,
            neutral = neutral,
            porn = porn,
            sexy = sexy,
            hot = hot,
            inferMs = SystemClock.elapsedRealtime() - t0,
        )
    }

    fun close() {
        synchronized(lock) {
            interpreter.close()
        }
    }

    private fun loadModel(context: Context, name: String): MappedByteBuffer {
        val cached = java.io.File(context.filesDir, name)
        if (!cached.exists() || cached.length() < 1000L) {
            context.assets.open(name).use { input ->
                cached.outputStream().use { output -> input.copyTo(output) }
            }
        }
        FileInputStream(cached).use { input ->
            return input.channel.map(FileChannel.MapMode.READ_ONLY, 0, cached.length())
        }
    }

    companion object {
        private const val TAG = "UbetraSmartCensor"
    }
}

