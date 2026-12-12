package com.tepmex.langswapbrowser.nlp

import android.content.Context
import java.io.File
import java.io.FileOutputStream
import java.security.MessageDigest
import java.util.zip.GZIPInputStream

object ModelStore {
    const val MODEL_FILE = "e5-small-int8-dynamic-128.tflite"
    const val EXPECTED_SIZE = 121894048L
    const val EXPECTED_SHA256 = "c240fa0d2961413e0230b1743fea98a70624a80ffa3b4cdb86bfb7bc22724631"

    fun modelFile(context: Context): File = File(context.filesDir, MODEL_FILE)

    fun ensureModel(context: Context): File {
        val target = modelFile(context)
        if (target.exists() && target.length() == EXPECTED_SIZE && sha256(target) == EXPECTED_SHA256) {
            return target
        }
        val tmp = File(context.filesDir, "$MODEL_FILE.tmp")
        FileOutputStream(tmp).use { output ->
            val names = context.assets.list("model")?.filter { it.startsWith("model.part") }?.sorted().orEmpty()
            require(names.isNotEmpty()) { "В приложении нет частей модели E5" }
            for (name in names) {
                context.assets.open("model/$name").use { input -> input.copyTo(output) }
            }
        }
        if (tmp.length() != EXPECTED_SIZE || sha256(tmp) != EXPECTED_SHA256) {
            tmp.delete()
            throw IllegalStateException("Собранная модель E5 не совпала с контрольной суммой")
        }
        if (target.exists()) target.delete()
        if (!tmp.renameTo(target)) {
            tmp.copyTo(target, overwrite = true)
            tmp.delete()
        }
        return target
    }

    fun ensureLemmas(context: Context): File {
        val target = File(context.filesDir, "lemmas.bin")
        if (target.exists() && target.length() > 16) return target
        val tmp = File(context.filesDir, "lemmas.bin.tmp")
        // Android unpacks .gz assets and drops the suffix, so the packaged name is lemmas.bin.
        val packed = context.assets.list("")?.toSet().orEmpty()
        tmp.outputStream().use { output ->
            when {
                "lemmas.bin" in packed -> context.assets.open("lemmas.bin").use { input -> input.copyTo(output) }
                else -> context.assets.open("lemmas.bin.gz").use { input ->
                    GZIPInputStream(input).use { gzip -> gzip.copyTo(output) }
                }
            }
        }
        if (target.exists()) target.delete()
        if (!tmp.renameTo(target)) {
            tmp.copyTo(target, overwrite = true)
            tmp.delete()
        }
        return target
    }

    fun tokenizerFile(context: Context): File {
        val target = File(context.filesDir, "tokenizer.json")
        if (target.exists() && target.length() > 1000) return target
        context.assets.open("tokenizer.json").use { input ->
            target.outputStream().use { output -> input.copyTo(output) }
        }
        return target
    }

    private fun sha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buffer = ByteArray(64 * 1024)
            while (true) {
                val read = input.read(buffer)
                if (read <= 0) break
                digest.update(buffer, 0, read)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }
}
