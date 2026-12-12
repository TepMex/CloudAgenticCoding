package com.tepmex.langswapbrowser.nlp

import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.sqrt

object Vectors {
    const val DIMENSION = 384

    fun decode(blob: ByteArray, dimension: Int = DIMENSION): FloatArray {
        require(blob.size == dimension * 4) { "Вектор должен содержать $dimension значений float32" }
        val buffer = ByteBuffer.wrap(blob).order(ByteOrder.LITTLE_ENDIAN)
        val values = FloatArray(dimension)
        for (i in 0 until dimension) {
            values[i] = buffer.float
        }
        return values
    }

    fun cosine(a: FloatArray, b: FloatArray): Float {
        val n = minOf(a.size, b.size)
        var dot = 0f
        var na = 0f
        var nb = 0f
        for (i in 0 until n) {
            dot += a[i] * b[i]
            na += a[i] * a[i]
            nb += b[i] * b[i]
        }
        val denom = sqrt(na) * sqrt(nb)
        return if (denom == 0f) 0f else dot / denom
    }

    fun l2Normalize(values: FloatArray): FloatArray {
        var sum = 0f
        for (v in values) sum += v * v
        val norm = sqrt(sum)
        if (norm == 0f) return values
        return FloatArray(values.size) { values[it] / norm }
    }
}
