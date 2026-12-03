package com.tepmex.kpt.domain

data class Chain(
    val id: Long,
    val createdAtMillis: Long,
    val slots: List<String>,
)

fun formatChain(slots: List<String>, stamp: String): String = buildString {
    appendLine("КПТ")
    appendLine(stamp)
    Step.entries.forEachIndexed { index, step ->
        appendLine()
        appendLine("${step.name} — ${step.english}")
        appendLine(step.russian)
        appendLine(slots.getOrElse(index) { "" })
    }
}.trimEnd()
