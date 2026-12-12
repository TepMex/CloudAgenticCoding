package com.tepmex.langswapbrowser.data

import java.io.File
import java.io.RandomAccessFile
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.channels.FileChannel
import java.nio.charset.StandardCharsets

class LemmaDictionary private constructor(
    private val buffer: ByteBuffer,
    private val count: Int,
    private val offsets: IntArray,
    private val blobStart: Int,
) {
    fun lemmaOf(form: String): String? {
        val key = form.lowercase().toByteArray(StandardCharsets.UTF_8)
        lookup(key)?.let { return it }
        val folded = form.lowercase().replace('ё', 'е').toByteArray(StandardCharsets.UTF_8)
        if (!folded.contentEquals(key)) {
            lookup(folded)?.let { return it }
        }
        return null
    }

    private fun lookup(key: ByteArray): String? {
        var low = 0
        var high = count - 1
        while (low <= high) {
            val mid = (low + high) ushr 1
            val cmp = compareKey(mid, key)
            when {
                cmp < 0 -> low = mid + 1
                cmp > 0 -> high = mid - 1
                else -> return readLemma(mid)
            }
        }
        return null
    }

    private fun compareKey(index: Int, key: ByteArray): Int {
        val pos = blobStart + offsets[index]
        val len = readU16(pos)
        val start = pos + 2
        val n = minOf(len, key.size)
        for (i in 0 until n) {
            val a = buffer.get(start + i).toInt() and 0xFF
            val b = key[i].toInt() and 0xFF
            if (a != b) return a - b
        }
        return len - key.size
    }

    private fun readLemma(index: Int): String {
        val pos = blobStart + offsets[index]
        val keyLen = readU16(pos)
        val lemmaPos = pos + 2 + keyLen
        val lemmaLen = readU16(lemmaPos)
        val bytes = ByteArray(lemmaLen)
        for (i in 0 until lemmaLen) {
            bytes[i] = buffer.get(lemmaPos + 2 + i)
        }
        return String(bytes, StandardCharsets.UTF_8)
    }

    private fun readU16(pos: Int): Int {
        val b0 = buffer.get(pos).toInt() and 0xFF
        val b1 = buffer.get(pos + 1).toInt() and 0xFF
        return b0 or (b1 shl 8)
    }

    companion object {
        fun open(file: File): LemmaDictionary {
            val raf = RandomAccessFile(file, "r")
            val mapped = raf.channel.map(FileChannel.MapMode.READ_ONLY, 0, raf.length())
            mapped.order(ByteOrder.LITTLE_ENDIAN)
            val magic = ByteArray(4)
            mapped.get(magic)
            require(String(magic, StandardCharsets.US_ASCII) == "LSB1") { "Неверный словарь лемм" }
            val count = mapped.int
            val offsets = IntArray(count) { mapped.int }
            val blobStart = mapped.position()
            return LemmaDictionary(mapped, count, offsets, blobStart)
        }
    }
}
