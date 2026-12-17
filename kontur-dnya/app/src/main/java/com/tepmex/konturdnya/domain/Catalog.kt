package com.tepmex.konturdnya.domain

object NameRules {
    fun normalize(raw: String): String = raw.trim().replace(Regex("\\s+"), " ")
}

sealed interface ActivityCommit {
    data object Clear : ActivityCommit
    data class Keep(val name: String, val created: Boolean) : ActivityCommit
    data object TooLong : ActivityCommit
}

object ActivityCatalog {
    const val MAX_LENGTH = 80
    const val SUGGESTION_LIMIT = 12

    fun resolve(raw: String, catalog: List<String>): ActivityCommit {
        val name = NameRules.normalize(raw)
        if (name.isEmpty()) return ActivityCommit.Clear
        if (name.length > MAX_LENGTH) return ActivityCommit.TooLong
        val existing = catalog.firstOrNull { it.equals(name, ignoreCase = true) }
        return if (existing != null) {
            ActivityCommit.Keep(existing, created = false)
        } else {
            ActivityCommit.Keep(name, created = true)
        }
    }

    /**
     * [catalog] is already in recently-used order.
     * An empty query returns that order. A query prefers prefix matches, then other substrings.
     */
    fun suggestions(query: String, catalog: List<String>, limit: Int = SUGGESTION_LIMIT): List<String> {
        val needle = NameRules.normalize(query).lowercase()
        if (needle.isEmpty()) return catalog.take(limit)
        return catalog
            .asSequence()
            .map { it to it.lowercase() }
            .filter { (_, lower) -> lower.contains(needle) }
            .sortedWith(compareBy<Pair<String, String>> { (_, lower) -> !lower.startsWith(needle) }.thenBy { it.second })
            .map { it.first }
            .take(limit)
            .toList()
    }
}

sealed interface ValueNameCheck {
    data class Ok(val name: String) : ValueNameCheck
    data object Blank : ValueNameCheck
    data object TooLong : ValueNameCheck
    data object Duplicate : ValueNameCheck
}

object ValueNames {
    const val MAX_LENGTH = 40

    fun validate(raw: String, existing: List<String>): ValueNameCheck {
        val name = NameRules.normalize(raw)
        if (name.isEmpty()) return ValueNameCheck.Blank
        if (name.length > MAX_LENGTH) return ValueNameCheck.TooLong
        if (existing.any { it.equals(name, ignoreCase = true) }) return ValueNameCheck.Duplicate
        return ValueNameCheck.Ok(name)
    }
}
