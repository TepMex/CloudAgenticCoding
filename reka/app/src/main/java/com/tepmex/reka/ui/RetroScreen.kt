package com.tepmex.reka.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SuggestionChip
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.tepmex.reka.domain.Board
import com.tepmex.reka.domain.BoardQueries
import com.tepmex.reka.domain.Palette
import com.tepmex.reka.domain.RuDates
import com.tepmex.reka.domain.WeekMath

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun RetroScreen(board: Board, ui: UiState, viewModel: RekaViewModel, modifier: Modifier = Modifier) {
    val retro = BoardQueries.retro(board, ui.week)
    val current = WeekMath.monday(ui.week) == WeekMath.monday(java.time.LocalDate.now())
    LazyColumn(
        modifier = modifier.fillMaxWidth(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Text("Ретроспектива", style = MaterialTheme.typography.headlineSmall)
            Text(
                if (current) "Эта неделя" else "Неделя",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            WeekPager(ui.week, viewModel::shiftWeek, viewModel::currentWeek)
        }
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Stat("Намерения", retro.intentions.size, Modifier.weight(1f))
                Stat("Совпало", retro.fulfilled.size, Modifier.weight(1f))
                Stat("Не сделано", retro.unfinished.size, Modifier.weight(1f))
                Stat("Вне плана", retro.unplanned.size, Modifier.weight(1f))
            }
        }
        item {
            Section("Совпало с планом", retro.fulfilled.map { line(board, it, "сделано на этой неделе") })
        }
        item {
            Section("Осталось намерением", retro.unfinished.map { line(board, it, "не сделано") })
        }
        if (retro.doneElsewhere.isNotEmpty()) {
            item {
                Section(
                    "Сделано в другую неделю",
                    retro.doneElsewhere.map { index ->
                        val done = board.entries[index].doneOn?.let(RuDates::full).orEmpty()
                        line(board, index, done)
                    },
                )
            }
        }
        item {
            Section("Факты из плана этой недели", retro.fromThisPlan.map { line(board, it, "из плана") })
        }
        if (retro.fromOtherPlan.isNotEmpty()) {
            item {
                Section("Факты из плана другой недели", retro.fromOtherPlan.map { line(board, it, "другая неделя") })
            }
        }
        item {
            Section("Появилось вне плана", retro.unplanned.map { line(board, it, "вне плана") })
        }
        item {
            Surface(shape = RoundedCornerShape(22.dp), color = MaterialTheme.colorScheme.surface, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Ценности", style = MaterialTheme.typography.titleLarge)
                    Text(
                        "В намерениях без ценности: ${retro.intentWithoutValue}. В фактах без ценности: ${retro.factWithoutValue}.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        board.values.forEachIndexed { index, value ->
                            val intent = index in retro.valuesInIntent
                            val fact = index in retro.valuesInFact
                            val note = when {
                                intent && fact -> "план и факт"
                                intent -> "только план"
                                fact -> "только факт"
                                else -> "не затронута"
                            }
                            SuggestionChip(onClick = {}, label = { Text("${value.name} · $note") }, enabled = intent || fact)
                        }
                    }
                }
            }
        }
        item {
            Surface(shape = RoundedCornerShape(22.dp), color = MaterialTheme.colorScheme.surface, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("Направления", style = MaterialTheme.typography.titleLarge)
                    retro.directions.forEach { compare ->
                        val tone = if (compare.direction >= 0) {
                            Palette.tone(board.directions[compare.direction].color)
                        } else {
                            Palette.unbound
                        }
                        val name = if (compare.direction >= 0) board.directions[compare.direction].name else "Без направления"
                        val dark = isSystemInDarkTheme()
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            Text(name, color = tone.ink(dark), fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                            Text("план ${compare.intentions}")
                            Text("  факт ${compare.facts}")
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun Stat(label: String, value: Int, modifier: Modifier = Modifier) {
    Surface(modifier, shape = RoundedCornerShape(16.dp), color = MaterialTheme.colorScheme.surface) {
        Column(Modifier.padding(horizontal = 8.dp, vertical = 12.dp)) {
            Text("$value", style = MaterialTheme.typography.headlineSmall, color = MaterialTheme.colorScheme.primary)
            Text(label, style = MaterialTheme.typography.labelMedium)
        }
    }
}

@Composable
private fun Section(title: String, lines: List<String>) {
    Surface(shape = RoundedCornerShape(22.dp), color = MaterialTheme.colorScheme.surface, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(title, style = MaterialTheme.typography.titleLarge)
            if (lines.isEmpty()) {
                Text("Пока пусто", color = MaterialTheme.colorScheme.onSurfaceVariant)
            } else {
                lines.forEach { line ->
                    Text(line, style = MaterialTheme.typography.bodyLarge)
                }
            }
        }
    }
}

private fun line(board: Board, index: Int, note: String): String {
    val entry = board.entries[index]
    val activity = board.activities.getOrNull(entry.activity)?.name
    val emoji = if (entry.emoji.isBlank()) "" else "${entry.emoji} "
    val tail = listOfNotNull(activity, note).joinToString(" · ")
    return "$emoji${entry.text} — $tail"
}
