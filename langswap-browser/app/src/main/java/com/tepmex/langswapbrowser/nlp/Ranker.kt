package com.tepmex.langswapbrowser.nlp

data class ScoredLabel(
    val label: String,
    val score: Float,
    val reject: Boolean,
    val lexemeId: Long?,
    val senseId: Long,
)

data class Policy(
    val score: Float?,
    val margin: Float,
    val negativeMargin: Float,
)

data class FormatDecision(
    val accepted: Boolean,
    val label: String?,
    val lexemeId: Long?,
    val senseId: Long?,
    val score: Float,
    val ranked: List<ScoredLabel>,
)

data class EnsembleDecision(
    val accepted: Boolean,
    val label: String?,
    val lexemeId: Long?,
    val senseId: Long?,
    val evaluatedFormats: List<String>,
)

object Ranker {
    fun rank(candidates: List<ScoredLabel>): List<ScoredLabel> {
        val best = LinkedHashMap<String, ScoredLabel>()
        for (candidate in candidates) {
            val previous = best[candidate.label]
            if (previous == null || candidate.score > previous.score) {
                best[candidate.label] = candidate
            }
        }
        return best.values.sortedWith(
            compareByDescending<ScoredLabel> { it.score }.thenBy { it.label },
        )
    }

    fun decide(candidates: List<ScoredLabel>, policy: Policy): FormatDecision {
        val ranked = rank(candidates)
        val positives = ranked.filter { !it.reject }
        val negatives = ranked.filter { it.reject }
        val bestPositive = positives.firstOrNull()
            ?: return FormatDecision(false, null, null, null, Float.NEGATIVE_INFINITY, ranked)
        val second = positives.getOrNull(1)
        val positiveGap = if (second == null) Float.POSITIVE_INFINITY else bestPositive.score - second.score
        val bestNegative = negatives.firstOrNull()
        val negativeGap = if (bestNegative == null) Float.POSITIVE_INFINITY else bestPositive.score - bestNegative.score
        val scoreOk = policy.score == null || bestPositive.score >= policy.score
        val accepted = scoreOk &&
            positiveGap >= policy.margin &&
            negativeGap >= policy.negativeMargin &&
            negativeGap > 0f
        return FormatDecision(
            accepted = accepted,
            label = if (accepted) bestPositive.label else null,
            lexemeId = if (accepted) bestPositive.lexemeId else null,
            senseId = if (accepted) bestPositive.senseId else null,
            score = bestPositive.score,
            ranked = ranked,
        )
    }

    fun vote(
        decisions: List<Pair<String, FormatDecision>>,
        minVotes: Int,
        noAcceptedDissent: Boolean,
    ): EnsembleDecision {
        val accepted = decisions.filter { it.second.accepted && it.second.label != null }
        val labels = accepted.map { it.second.label!! }.distinct()
        if (noAcceptedDissent && labels.size > 1) {
            return EnsembleDecision(false, null, null, null, decisions.map { it.first })
        }
        val counts = accepted.groupingBy { it.second.label!! }.eachCount()
        val winner = counts.maxWithOrNull(compareBy<Map.Entry<String, Int>> { it.value }.thenByDescending { it.key })
            ?: return EnsembleDecision(false, null, null, null, decisions.map { it.first })
        if (winner.value < minVotes) {
            return EnsembleDecision(false, null, null, null, decisions.map { it.first })
        }
        val chosen = accepted.first { it.second.label == winner.key }.second
        return EnsembleDecision(true, chosen.label, chosen.lexemeId, chosen.senseId, decisions.map { it.first })
    }

    fun cascade(
        formats: List<String>,
        minVotes: Int,
        noAcceptedDissent: Boolean,
        evaluate: (String) -> FormatDecision,
    ): EnsembleDecision {
        val decisions = mutableListOf<Pair<String, FormatDecision>>()
        val acceptedLabels = mutableListOf<String>()
        for ((index, format) in formats.withIndex()) {
            val decision = evaluate(format)
            decisions += format to decision
            if (decision.accepted && decision.label != null) {
                acceptedLabels += decision.label
                if (noAcceptedDissent && acceptedLabels.distinct().size > 1) {
                    return EnsembleDecision(false, null, null, null, decisions.map { it.first })
                }
            }
            val remaining = formats.size - index - 1
            val bestVotes = acceptedLabels.groupingBy { it }.eachCount().values.maxOrNull() ?: 0
            if (bestVotes + remaining < minVotes) {
                return EnsembleDecision(false, null, null, null, decisions.map { it.first })
            }
        }
        return vote(decisions, minVotes, noAcceptedDissent)
    }

    fun knowledgeAllows(lexemeId: Long?, knownLexemes: Set<Long>): Boolean {
        return lexemeId != null && lexemeId in knownLexemes
    }
}
