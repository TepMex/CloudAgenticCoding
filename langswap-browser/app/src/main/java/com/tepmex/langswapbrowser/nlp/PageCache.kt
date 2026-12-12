package com.tepmex.langswapbrowser.nlp

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest

class PageCache(private val dir: File) {
    init {
        dir.mkdirs()
    }

    fun key(fingerprint: String, mode: String, sentence: String): String {
        val digest = MessageDigest.getInstance("SHA-256")
        digest.update("v1|$fingerprint|$mode|$sentence".toByteArray())
        return digest.digest().joinToString("") { "%02x".format(it) }
    }

    fun read(key: String): List<Substitution>? {
        val file = File(dir, "$key.json")
        if (!file.exists()) return null
        return try {
            val array = JSONArray(file.readText())
            buildList {
                for (i in 0 until array.length()) {
                    val item = array.getJSONObject(i)
                    add(
                        Substitution(
                            start = item.getInt("start"),
                            end = item.getInt("end"),
                            original = item.getString("original"),
                            sentence = item.getString("sentence"),
                            expression = item.getString("expression"),
                            pinyin = item.getString("pinyin"),
                            meaning = item.getString("meaning"),
                            lexemeId = item.getLong("lexemeId"),
                            label = item.getString("label"),
                        ),
                    )
                }
            }
        } catch (_: Exception) {
            null
        }
    }

    fun write(key: String, substitutions: List<Substitution>) {
        val array = JSONArray()
        for (item in substitutions) {
            array.put(
                JSONObject()
                    .put("start", item.start)
                    .put("end", item.end)
                    .put("original", item.original)
                    .put("sentence", item.sentence)
                    .put("expression", item.expression)
                    .put("pinyin", item.pinyin)
                    .put("meaning", item.meaning)
                    .put("lexemeId", item.lexemeId)
                    .put("label", item.label),
            )
        }
        val file = File(dir, "$key.json")
        val tmp = File(dir, "$key.json.tmp")
        tmp.writeText(array.toString())
        if (file.exists()) file.delete()
        tmp.renameTo(file)
    }

    fun clear() {
        dir.listFiles()?.forEach { it.delete() }
    }

    fun size(): Int = dir.listFiles()?.count { it.name.endsWith(".json") } ?: 0
}

data class Substitution(
    val start: Int,
    val end: Int,
    val original: String,
    val sentence: String,
    val expression: String,
    val pinyin: String,
    val meaning: String,
    val lexemeId: Long,
    val label: String,
)
