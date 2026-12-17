package com.tepmex.reka.domain

/**
 * Inserts soft hyphens so a narrow map column wraps Russian labels on syllable
 * boundaries. The platform line breaker otherwise slices a word wherever the
 * line ends, which leaves a single letter on the next line.
 */
object RuHyphen {
    const val SHY = '\u00AD'

    private val vowels = "аеёиоуыэюя".toSet()
    private val signs = "ьъй".toSet()
    private val onsets = setOf(
        "бл", "вл", "гл", "дл", "жл", "зл", "кл", "мл", "пл", "сл", "тл", "фл", "хл", "чл", "шл",
        "бр", "вр", "гр", "др", "жр", "зр", "кр", "пр", "ср", "тр", "фр", "хр",
        "ск", "ст", "сп",
        "скл", "скр", "ств", "стр", "спр",
        "жд", "зд",
    )

    fun mark(text: String): String = buildString(text.length + 4) {
        var index = 0
        while (index < text.length) {
            val char = text[index]
            if (char.isWhitespace()) {
                append(char)
                index++
            } else {
                val start = index
                while (index < text.length && !text[index].isWhitespace()) index++
                append(markToken(text.substring(start, index)))
            }
        }
    }

    private fun markToken(token: String): String {
        if (token.length < 4 || token.any { it == '-' || it == SHY }) return token
        val breaks = when {
            token.all(::isCyrillicLetter) -> cyrillicBreaks(token)
            token.all(::isLatinLetter) -> latinBreaks(token)
            else -> emptyList()
        }
        if (breaks.isEmpty()) return token
        return buildString(token.length + breaks.size) {
            var start = 0
            for (at in breaks) {
                append(token, start, at).append(SHY)
                start = at
            }
            append(token, start, token.length)
        }
    }

    private fun cyrillicBreaks(word: String): List<Int> {
        val vowelsAt = word.indices.filter { isVowel(word[it]) }
        val breaks = ArrayList<Int>(vowelsAt.size)
        for (pair in 0 until vowelsAt.size - 1) {
            val clusterStart = vowelsAt[pair] + 1
            val clusterEnd = vowelsAt[pair + 1]
            val at = clusterStart + breakOffset(word.substring(clusterStart, clusterEnd))
            if (at >= 2 && word.length - at >= 4) breaks.add(at)
        }
        return breaks
    }

    private fun breakOffset(cluster: String): Int {
        if (cluster.isEmpty()) return 0
        val lead = cluster.indexOfFirst { !isSign(it) }
        if (lead < 0) return cluster.length
        val rest = cluster.substring(lead)
        val units = unitLengths(rest)
        if (units.isEmpty()) return lead
        val onset = buildString {
            for (char in rest) {
                if (!isConsonant(char)) break
                append(char.lowercaseChar())
            }
        }
        if (units.size == 1 || onset in onsets) return lead
        return lead + units[0]
    }

    private fun unitLengths(rest: String): List<Int> {
        val lengths = ArrayList<Int>(rest.length)
        var index = 0
        while (index < rest.length) {
            if (!isConsonant(rest[index])) break
            var length = 1
            while (index + length < rest.length && isSign(rest[index + length])) length++
            lengths.add(length)
            index += length
        }
        return lengths
    }

    private fun latinBreaks(token: String): List<Int> {
        val breaks = ArrayList<Int>(1)
        for (index in token.indices) {
            val suffix = token.length - index
            val char = token[index]
            if (index >= 2 && suffix >= 4 && char.isUpperCase() && token[index - 1].isLowerCase()) {
                breaks.add(index)
            }
        }
        return breaks
    }

    private fun isVowel(char: Char) = char.lowercaseChar() in vowels

    private fun isSign(char: Char) = char.lowercaseChar() in signs

    private fun isConsonant(char: Char) = isCyrillicLetter(char) && !isVowel(char) && !isSign(char)

    private fun isCyrillicLetter(char: Char) =
        char in 'а'..'я' || char in 'А'..'Я' || char == 'ё' || char == 'Ё'

    private fun isLatinLetter(char: Char) = char in 'a'..'z' || char in 'A'..'Z'
}
