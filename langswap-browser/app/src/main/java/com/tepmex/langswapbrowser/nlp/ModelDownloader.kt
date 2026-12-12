package com.tepmex.langswapbrowser.nlp

import android.content.Context
import java.io.FilterInputStream
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL

object ModelDownloader {
    fun download(context: Context, onProgress: (Float) -> Unit): java.io.File {
        val target = ModelStore.modelFile(context)
        val existing = ModelStore.installedModel(context)
        if (existing != null) return existing
        val tmp = java.io.File(context.filesDir, "${ModelStore.MODEL_FILE}.tmp")
        if (tmp.exists()) tmp.delete()
        var received = 0L
        try {
            java.io.FileOutputStream(tmp).use { output ->
                for (index in 0 until ModelStore.PART_COUNT) {
                    open(ModelStore.partUrl(index)).use { input ->
                        val buffer = ByteArray(64 * 1024)
                        while (true) {
                            val read = input.read(buffer)
                            if (read <= 0) break
                            output.write(buffer, 0, read)
                            received += read
                            onProgress((received.toFloat() / ModelStore.EXPECTED_SIZE).coerceIn(0f, 1f))
                        }
                    }
                }
            }
            if (!ModelStore.isValid(tmp)) {
                tmp.delete()
                throw IllegalStateException("Скачанная модель не совпала с контрольной суммой")
            }
            if (target.exists()) target.delete()
            if (!tmp.renameTo(target)) {
                tmp.copyTo(target, overwrite = true)
                tmp.delete()
            }
            return target
        } catch (error: Exception) {
            tmp.delete()
            throw error
        }
    }

    internal fun open(url: String): InputStream {
        var current = url
        repeat(5) {
            val connection = URL(current).openConnection() as HttpURLConnection
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 20_000
            connection.readTimeout = 60_000
            connection.setRequestProperty("Accept", "*/*")
            connection.setRequestProperty("User-Agent", "LangSwapBrowser")
            connection.connect()
            val code = connection.responseCode
            if (code in 300..399) {
                val location = connection.getHeaderField("Location")
                connection.disconnect()
                if (location.isNullOrBlank()) throw IllegalStateException("Редирект без адреса")
                current = URL(URL(current), location).toString()
                return@repeat
            }
            if (code != HttpURLConnection.HTTP_OK) {
                connection.disconnect()
                throw IllegalStateException("Не удалось скачать модель: HTTP $code")
            }
            return object : FilterInputStream(connection.inputStream) {
                override fun close() {
                    super.close()
                    connection.disconnect()
                }
            }
        }
        throw IllegalStateException("Слишком много переадресаций при загрузке модели")
    }
}
