package com.tepmex.langswapbrowser.data

data class ModelSettings(
    val schemaVersion: String,
    val aliasMap: Map<String, String>,
    val window: Int,
    val tokenRegex: String,
    val caseInsensitive: Boolean,
    val lowercase: Boolean,
    val replaceYo: Boolean,
    val queryPrefix: String,
    val maxLength: Int,
    val policies: Map<String, com.tepmex.langswapbrowser.nlp.Policy>,
    val defaultMode: String,
    val modes: Map<String, EnsembleMode>,
    val formats: Map<String, String>,
)

data class EnsembleMode(
    val name: String,
    val formats: List<String>,
    val minVotes: Int,
    val noAcceptedDissent: Boolean,
)

data class Lexeme(
    val id: Long,
    val expression: String,
    val pinyin: String,
    val meaning: String,
)

data class CandidateContext(
    val contextId: Long,
    val senseId: Long,
    val label: String,
    val reject: Boolean,
    val lexemeId: Long?,
    val vectors: Map<String, FloatArray>,
)

data class LexiconInfo(
    val path: String,
    val fingerprint: String,
    val lexemeCount: Int,
    val knownCount: Int,
    val contextCount: Int,
    val modelId: String,
    val revision: String,
)
