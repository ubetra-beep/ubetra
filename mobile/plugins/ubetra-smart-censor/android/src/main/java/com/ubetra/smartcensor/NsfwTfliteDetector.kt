package com.ubetra.smartcensor

import android.content.Context
import android.graphics.Bitmap
import org.tensorflow.lite.Interpreter
import java.io.FileInputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.MappedByteBuffer
import java.nio.channels.FileChannel

data class CensorBox(val left: Int, val top: Int, val right: Int, val bottom: Int)

class NsfwTfliteDetector(context: Context) {
    private val interpreter: Interpreter
    private val labels: List<String>
    private val input = ByteBuffer.allocateDirect(1 * 224 * 224 * 3 * 4).order(ByteOrder.nativeOrder())
    private val output = Array(1) { FloatArray(5) }

    init {
        interpreter = Interpreter(loadModel(context, "nsfw_mobilenet.tflite"))
        labels = context.assets.open("nsfw_labels.txt").bufferedReader().readLines().map { it.trim() }.filter { it.isNotEmpty() }
    }

    fun detect(frame: Bitmap, threshold: Float): List<CensorBox> {
        val boxes = mutableListOf<CensorBox>()
        val cols = 3
        val rows = 4
        val tileW = (frame.width / cols).coerceAtLeast(1)
        val tileH = (frame.height / rows).coerceAtLeast(1)
        if (isHot(frame, threshold)) {
            // Full-frame hit still uses tiles so covers stay local when possible.
        }
        for (row in 0 until rows) {
            for (col in 0 until cols) {
                val left = col * tileW
                val top = row * tileH
                val right = if (col == cols - 1) frame.width else left + tileW
                val bottom = if (row == rows - 1) frame.height else top + tileH
                val tile = Bitmap.createBitmap(frame, left, top, (right - left).coerceAtLeast(1), (bottom - top).coerceAtLeast(1))
                val hot = isHot(tile, threshold)
                tile.recycle()
                if (hot) boxes.add(CensorBox(left, top, right, bottom))
            }
        }
        if (boxes.isEmpty() && isHot(frame, threshold)) {
            boxes.add(CensorBox(0, 0, frame.width, frame.height))
        }
        return boxes
    }

    private fun isHot(src: Bitmap, threshold: Float): Boolean {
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
        var porn = 0f
        var sexy = 0f
        var hentai = 0f
        labels.forEachIndexed { i, label ->
            val score = scores.getOrElse(i) { 0f }
            when (label.lowercase()) {
                "porn" -> porn = score
                "sexy" -> sexy = score
                "hentai" -> hentai = score
            }
        }
        return porn >= threshold || hentai >= threshold || sexy >= (threshold + 0.08f).coerceAtMost(0.92f)
    }

    fun close() {
        interpreter.close()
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
}
