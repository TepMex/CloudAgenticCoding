package com.tepmex.langswapbrowser.nlp

import org.json.JSONObject
import java.io.File
import java.nio.charset.StandardCharsets
import java.util.Base64

class XlmTokenizer private constructor(
    private val pieces: HashMap<String, Piece>,
    private val maxPieceChars: Int,
    private val unkId: Int,
    private val unkScore: Float,
    private val charsmap: PrecompiledCharsmap?,
) {
    data class Piece(val id: Int, val score: Float)

    data class Encoding(val ids: IntArray, val mask: IntArray)

    fun encode(text: String, maxLength: Int = SEQ_LEN): Encoding {
        val normalized = normalize(text)
        val spaced = metaspace(normalized)
        val tokens = unigram(spaced)
        val ids = ArrayList<Int>(tokens.size + 2)
        ids += BOS
        ids += tokens
        ids += EOS
        val clipped = if (ids.size > maxLength) ids.subList(0, maxLength) else ids
        val outIds = IntArray(maxLength) { PAD }
        val mask = IntArray(maxLength)
        for (i in clipped.indices) {
            outIds[i] = clipped[i]
            mask[i] = 1
        }
        return Encoding(outIds, mask)
    }

    fun encodeIds(text: String): List<Int> {
        val normalized = normalize(text)
        val spaced = metaspace(normalized)
        val tokens = unigram(spaced)
        return listOf(BOS) + tokens + EOS
    }

    private fun normalize(text: String): String {
        val mapped = charsmap?.normalize(text) ?: text
        return mapped.replace(Regex(" {2,}"), " ")
    }

    private fun metaspace(text: String): String {
        val prefixed = if (text.startsWith(" ")) text else " $text"
        return prefixed.replace(' ', '▁')
    }

    private fun unigram(text: String): List<Int> {
        if (text.isEmpty()) return emptyList()
        val chars = text.toList() // UTF-16 units; pieces are stored as strings
        val n = text.length
        val best = FloatArray(n + 1) { Float.NEGATIVE_INFINITY }
        val prev = IntArray(n + 1) { -1 }
        val prevId = IntArray(n + 1) { unkId }
        best[0] = 0f
        for (i in 0 until n) {
            if (best[i] == Float.NEGATIVE_INFINITY) continue
            val limit = minOf(n, i + maxPieceChars)
            var matched = false
            for (j in i + 1..limit) {
                val piece = text.substring(i, j)
                val found = pieces[piece] ?: continue
                matched = true
                val score = best[i] + found.score
                if (score > best[j]) {
                    best[j] = score
                    prev[j] = i
                    prevId[j] = found.id
                }
            }
            val next = i + Character.charCount(text.codePointAt(i))
            if (next <= n) {
                val score = best[i] + unkScore
                if (!matched || score > best[next] && pieces[text.substring(i, next)] == null) {
                    if (score > best[next]) {
                        best[next] = score
                        prev[next] = i
                        prevId[next] = unkId
                    }
                } else if (best[next] == Float.NEGATIVE_INFINITY) {
                    best[next] = score
                    prev[next] = i
                    prevId[next] = unkId
                }
            }
        }
        if (prev[n] < 0) return listOf(unkId)
        val ids = ArrayList<Int>()
        var cursor = n
        while (cursor > 0) {
            ids += prevId[cursor]
            cursor = prev[cursor]
            if (cursor < 0) break
        }
        ids.reverse()
        return fuseUnk(ids)
    }

    private fun fuseUnk(ids: List<Int>): List<Int> {
        if (ids.isEmpty()) return ids
        val out = ArrayList<Int>(ids.size)
        for (id in ids) {
            if (id == unkId && out.lastOrNull() == unkId) continue
            out += id
        }
        return out
    }

    companion object {
        const val SEQ_LEN = 128
        const val BOS = 0
        const val PAD = 1
        const val EOS = 2

        fun load(file: File): XlmTokenizer = parse(file.readText(StandardCharsets.UTF_8))

        fun parse(json: String): XlmTokenizer {
            val root = JSONObject(json)
            val model = root.getJSONObject("model")
            val vocab = model.getJSONArray("vocab")
            val pieces = HashMap<String, Piece>(vocab.length() * 2)
            var minScore = 0f
            var maxChars = 1
            val unkId = model.optInt("unk_id", 3)
            for (i in 0 until vocab.length()) {
                val item = vocab.getJSONArray(i)
                val piece = item.getString(0)
                val score = item.getDouble(1).toFloat()
                pieces[piece] = Piece(i, score)
                if (score < minScore) minScore = score
                if (piece.length > maxChars) maxChars = piece.length
            }
            val charsmap = root.optJSONObject("normalizer")?.let { readCharsmap(it) }
            return XlmTokenizer(pieces, maxChars.coerceAtMost(64), unkId, minScore - 10f, charsmap)
        }

        private fun readCharsmap(normalizer: JSONObject): PrecompiledCharsmap? {
            if (normalizer.optString("type") == "Precompiled") {
                return PrecompiledCharsmap.fromBase64(normalizer.getString("precompiled_charsmap"))
            }
            val sequence = normalizer.optJSONArray("normalizers") ?: return null
            for (i in 0 until sequence.length()) {
                val item = sequence.getJSONObject(i)
                if (item.optString("type") == "Precompiled") {
                    return PrecompiledCharsmap.fromBase64(item.getString("precompiled_charsmap"))
                }
            }
            return null
        }
    }
}

class PrecompiledCharsmap(
    private val units: IntArray,
    private val normalized: ByteArray,
) {
    fun normalize(original: String): String {
        val out = StringBuilder(original.length)
        for (grapheme in graphemes(original)) {
            val bytes = grapheme.toByteArray(StandardCharsets.UTF_8)
            if (bytes.size < 6) {
                val mapped = transform(bytes)
                if (mapped != null) {
                    out.append(mapped)
                    continue
                }
            }
            var index = 0
            while (index < grapheme.length) {
                val cp = grapheme.codePointAt(index)
                val part = String(Character.toChars(cp))
                val mapped = transform(part.toByteArray(StandardCharsets.UTF_8))
                if (mapped != null) out.append(mapped) else out.append(part)
                index += Character.charCount(cp)
            }
        }
        return out.toString()
    }

    private fun transform(bytes: ByteArray): String? {
        val results = commonPrefixSearch(bytes)
        if (results.isEmpty()) return null
        val index = results[0]
        if (index < 0 || index >= normalized.size) return null
        var end = index
        while (end < normalized.size && normalized[end] != 0.toByte()) end++
        return String(normalized, index, end - index, StandardCharsets.UTF_8)
    }

    private fun commonPrefixSearch(key: ByteArray): List<Int> {
        val results = ArrayList<Int>()
        if (units.isEmpty()) return results
        var nodePos = 0
        var unit = units[nodePos]
        nodePos = nodePos xor offset(unit)
        for (raw in key) {
            val c = raw.toInt() and 0xFF
            if (c == 0) break
            nodePos = nodePos xor c
            if (nodePos < 0 || nodePos >= units.size) return results
            unit = units[nodePos]
            if (label(unit) != c) return results
            nodePos = nodePos xor offset(unit)
            if (hasLeaf(unit)) {
                if (nodePos < 0 || nodePos >= units.size) return results
                results += value(units[nodePos])
            }
        }
        return results
    }

    companion object {
        fun fromBase64(value: String): PrecompiledCharsmap {
            val blob = Base64.getDecoder().decode(value)
            val trieSize = le32(blob, 0)
            val count = trieSize / 4
            val units = IntArray(count)
            var pos = 4
            for (i in 0 until count) {
                units[i] = le32(blob, pos)
                pos += 4
            }
            val normalized = blob.copyOfRange(pos, blob.size)
            return PrecompiledCharsmap(units, normalized)
        }

        private fun le32(blob: ByteArray, pos: Int): Int {
            return (blob[pos].toInt() and 0xFF) or
                ((blob[pos + 1].toInt() and 0xFF) shl 8) or
                ((blob[pos + 2].toInt() and 0xFF) shl 16) or
                ((blob[pos + 3].toInt() and 0xFF) shl 24)
        }

        private fun hasLeaf(unit: Int): Boolean = ((unit ushr 8) and 1) == 1

        private fun value(unit: Int): Int = unit and ((1 shl 31) - 1)

        private fun label(unit: Int): Int = unit and ((1 shl 31) or 0xFF)

        private fun offset(unit: Int): Int {
            val shift = (unit and (1 shl 9)) ushr 6
            return (unit ushr 10) shl shift
        }

        private fun graphemes(text: String): List<String> {
            val out = ArrayList<String>()
            var i = 0
            while (i < text.length) {
                val start = i
                val cp = text.codePointAt(i)
                i += Character.charCount(cp)
                while (i < text.length) {
                    val next = text.codePointAt(i)
                    val type = Character.getType(next)
                    if (type == Character.NON_SPACING_MARK.toInt() ||
                        type == Character.COMBINING_SPACING_MARK.toInt() ||
                        type == Character.ENCLOSING_MARK.toInt()
                    ) {
                        i += Character.charCount(next)
                    } else {
                        break
                    }
                }
                out += text.substring(start, i)
            }
            return out
        }
    }
}
