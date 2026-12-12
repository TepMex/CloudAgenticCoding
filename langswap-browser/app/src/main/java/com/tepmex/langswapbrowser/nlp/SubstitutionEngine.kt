package com.tepmex.langswapbrowser.nlp

import com.tepmex.langswapbrowser.data.LemmaDictionary
import com.tepmex.langswapbrowser.data.LexiconDatabase
import java.util.concurrent.ConcurrentHashMap

class SubstitutionEngine(
    private val lexicon: LexiconDatabase,
    private val lemmas: LemmaDictionary,
    private val embedder: TextEmbedder,
    private val cache: PageCache,
    private val modeName: String,
) {
    private val embeddingCache = ConcurrentHashMap<String, FloatArray>()
    private val settings = lexicon.settings
    private val pattern: Regex = Regex(
        settings.tokenRegex,
        if (settings.caseInsensitive) setOf(RegexOption.IGNORE_CASE) else emptySet(),
    )

    fun processSentence(sentence: String): List<Substitution> {
        val cacheKey = cache.key(lexicon.info.fingerprint, modeName, sentence)
        cache.read(cacheKey)?.let { return it }
        val result = compute(sentence)
        cache.write(cacheKey, result)
        return result
    }

    private fun compute(sentence: String): List<Substitution> {
        val mode = settings.modes[modeName]
            ?: settings.modes[settings.defaultMode]
            ?: settings.modes["strict_3"]
            ?: return emptyList()
        val tokens = TextPrep.tokenize(sentence, pattern)
        val found = mutableListOf<Substitution>()
        var plainVector: FloatArray? = null
        val plainText = settings.queryPrefix + sentence

        for (token in tokens) {
            val lemma = lemmatize(token.surface)
            if (!lexicon.isAlias(lemma)) continue
            val candidates = lexicon.candidates(lemma)
            if (candidates.isEmpty()) continue

            val decision = Ranker.cascade(
                formats = mode.formats,
                minVotes = mode.minVotes,
                noAcceptedDissent = mode.noAcceptedDissent,
            ) { format ->
                val queryText = if (format == "plain") {
                    plainText
                } else {
                    settings.queryPrefix + TextPrep.formatQuery(
                        format = format,
                        sentence = sentence,
                        start = token.start,
                        end = token.end,
                        alias = lemma,
                        window = settings.window,
                        pattern = pattern,
                    )
                }
                val query = if (format == "plain") {
                    plainVector ?: embedCached(queryText).also { plainVector = it }
                } else {
                    embedCached(queryText)
                }
                val scored = candidates.mapNotNull { candidate ->
                    val vector = candidate.vectors[format] ?: return@mapNotNull null
                    ScoredLabel(
                        label = candidate.label,
                        score = Vectors.cosine(query, vector),
                        reject = candidate.reject,
                        lexemeId = candidate.lexemeId,
                        senseId = candidate.senseId,
                    )
                }
                val policy = settings.policies[format] ?: Policy(null, 0f, 0f)
                Ranker.decide(scored, policy)
            }

            if (!decision.accepted || decision.lexemeId == null) continue
            // Knowledge is checked only after ranking every matching sense, including rejects,
            // and after the ensemble decision. A weaker known label is not used as fallback.
            if (!Ranker.knowledgeAllows(decision.lexemeId, lexicon.knownIds())) continue
            val lexeme = lexicon.lexeme(decision.lexemeId) ?: continue
            found += Substitution(
                start = token.utf16Start,
                end = token.utf16End,
                original = token.surface,
                sentence = sentence,
                expression = lexeme.expression,
                pinyin = lexeme.pinyin,
                meaning = lexeme.meaning,
                lexemeId = lexeme.id,
                label = decision.label.orEmpty(),
            )
        }
        return found
    }

    private fun embedCached(text: String): FloatArray {
        embeddingCache[text]?.let { return it }
        val vector = embedder.embed(text)
        embeddingCache[text] = vector
        return vector
    }

    private fun lemmatize(surface: String): String {
        val parsed = lemmas.lemmaOf(surface) ?: TextPrep.normalizeLemma(
            surface,
            settings.lowercase,
            settings.replaceYo,
        )
        val normalized = TextPrep.normalizeLemma(parsed, settings.lowercase, settings.replaceYo)
        val mapped = settings.aliasMap[normalized] ?: settings.aliasMap[parsed] ?: normalized
        return TextPrep.normalizeLemma(mapped, settings.lowercase, settings.replaceYo)
    }
}
