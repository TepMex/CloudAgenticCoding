package com.tepmex.kpt.domain

data class Draft(
    val slots: List<String> = List(Step.entries.size) { "" },
    val index: Int = 0,
    val reached: Int = 0,
    val epoch: Int = 0,
)

fun Draft.isPristine(): Boolean {
    val draft = normalized()
    return draft.index == 0 && draft.reached == 0 && draft.slots.all { it.isBlank() }
}

sealed interface SaveResult {
    data object Blank : SaveResult
    data class Advanced(val draft: Draft) : SaveResult
    data class NeedStep(val draft: Draft, val step: Step) : SaveResult
    data class Ready(val draft: Draft) : SaveResult
}

object DiaryActions {
    fun edit(draft: Draft, text: String): Draft {
        val current = draft.normalized()
        return current.copy(slots = current.slots.replaceAt(current.index, text))
    }

    fun save(draft: Draft): SaveResult {
        val current = draft.normalized()
        val trimmedCurrent = current.slots[current.index].trim()
        if (trimmedCurrent.isEmpty()) return SaveResult.Blank
        val slots = current.slots.replaceAt(current.index, trimmedCurrent)
        val last = Step.entries.lastIndex
        if (current.index < last) {
            val next = current.index + 1
            return SaveResult.Advanced(
                current.copy(
                    slots = slots,
                    index = next,
                    reached = maxOf(current.reached, next),
                    epoch = current.epoch + 1,
                ),
            )
        }
        val trimmed = slots.map { it.trim() }
        val missing = trimmed.indexOfFirst { it.isEmpty() }
        if (missing >= 0) {
            return SaveResult.NeedStep(
                draft = current.copy(
                    slots = trimmed,
                    index = missing,
                    epoch = current.epoch + 1,
                ),
                step = Step.entries[missing],
            )
        }
        return SaveResult.Ready(
            current.copy(slots = trimmed, epoch = current.epoch + 1),
        )
    }

    fun back(draft: Draft): Draft? = move(draft) { index, _ -> index - 1 }

    fun forward(draft: Draft): Draft? = move(draft) { index, reached ->
        if (index < reached) index + 1 else null
    }

    fun jump(draft: Draft, index: Int): Draft? = move(draft) { current, reached ->
        if (index in 0..reached && index != current) index else null
    }

    fun reset(draft: Draft): Draft = Draft(epoch = draft.normalized().epoch + 1)

    fun canBack(draft: Draft): Boolean = draft.normalized().index > 0

    fun canForward(draft: Draft): Boolean {
        val current = draft.normalized()
        return current.index < current.reached
    }

    private fun move(draft: Draft, target: (index: Int, reached: Int) -> Int?): Draft? {
        val current = draft.normalized()
        val index = target(current.index, current.reached) ?: return null
        if (index !in 0..current.reached) return null
        return current.copy(
            slots = current.slots.replaceAt(current.index, current.slots[current.index].trim()),
            index = index,
            epoch = current.epoch + 1,
        )
    }
}

private fun Draft.normalized(): Draft {
    val size = Step.entries.size
    val slots = List(size) { index -> this.slots.getOrElse(index) { "" } }
    val reached = reached.coerceIn(0, size - 1)
    val index = this.index.coerceIn(0, reached)
    return copy(slots = slots, index = index, reached = reached)
}

private fun List<String>.replaceAt(index: Int, value: String): List<String> =
    mapIndexed { i, item -> if (i == index) value else item }
