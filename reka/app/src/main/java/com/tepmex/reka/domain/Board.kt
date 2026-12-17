package com.tepmex.reka.domain

import java.time.LocalDate

data class Board(
    val values: List<ValueNode>,
    val directions: List<DirectionNode>,
    val activities: List<ActivityCard>,
    val entries: List<JournalEntry>,
    val demo: Boolean,
)

data class ValueNode(val name: String, val icon: String)

data class DirectionNode(val name: String, val icon: String, val color: Int)

data class ActivityCard(
    val name: String,
    val direction: Int,
    val nextAction: String,
    val resume: String,
    val values: List<Int>,
)

data class JournalEntry(
    val text: String,
    val activity: Int,
    val planWeek: LocalDate?,
    val doneOn: LocalDate?,
    val main: Boolean,
    val emoji: String,
)

sealed interface Focus {
    data class Value(val index: Int) : Focus
    data class Direction(val index: Int) : Focus
}

object EmojiSuggestions {
    val all = listOf(
        "📖", "🧠", "🇨🇳", "💻", "🛠️", "📩", "📞", "🏡",
        "📄", "💰", "🏊", "🐕", "🎮", "🎧", "❤️", "☕", "🌿", "🎯",
    )
}

const val MAIN_TASK_CAP = 7
