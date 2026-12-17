package com.tepmex.reka.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.StarBorder
import androidx.compose.material.icons.outlined.Circle
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.tepmex.reka.domain.Board
import com.tepmex.reka.domain.BoardQueries
import com.tepmex.reka.domain.JournalEntry
import com.tepmex.reka.domain.MAIN_TASK_CAP
import com.tepmex.reka.domain.Palette
import com.tepmex.reka.domain.RuDates
import com.tepmex.reka.domain.WeekMath
import java.time.LocalDate

@Composable
fun WeekScreen(board: Board, ui: UiState, today: LocalDate, viewModel: RekaViewModel, modifier: Modifier = Modifier) {
    val lists = BoardQueries.weekLists(board, ui.week, ui.directionFilter, ui.mainOnly, ui.doneSource)
    val mains = BoardQueries.countMain(board, ui.week)
    val current = WeekMath.monday(today) == WeekMath.monday(ui.week)
    LazyColumn(
        modifier = modifier.fillMaxWidth(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                Text(if (current) "Эта неделя" else "Неделя", style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
                WeekPager(ui.week, viewModel::shiftWeek, viewModel::currentWeek)
            }
        }
        item {
            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                item {
                    FilterChip(
                        selected = ui.directionFilter == -1,
                        onClick = { viewModel.setFilter(-1) },
                        label = { Text("Все направления") },
                    )
                }
                items(board.directions.size) { index ->
                    FilterChip(
                        selected = ui.directionFilter == index,
                        onClick = { viewModel.setFilter(index) },
                        label = { Text(board.directions[index].name) },
                    )
                }
                item {
                    FilterChip(
                        selected = ui.directionFilter == -2,
                        onClick = { viewModel.setFilter(-2) },
                        label = { Text("Без направления") },
                    )
                }
            }
        }
        item {
            BoxWithConstraints(Modifier.fillMaxWidth()) {
                if (maxWidth >= 720.dp) {
                    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        LogColumn(board, lists.todo, planned = true, mains = mains, mainOnly = ui.mainOnly, source = ui.doneSource, viewModel = viewModel, modifier = Modifier.weight(1f))
                        LogColumn(board, lists.done, planned = false, mains = mains, mainOnly = ui.mainOnly, source = ui.doneSource, viewModel = viewModel, modifier = Modifier.weight(1f))
                    }
                } else {
                    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        LogColumn(board, lists.todo, true, mains, ui.mainOnly, ui.doneSource, viewModel)
                        LogColumn(board, lists.done, false, mains, ui.mainOnly, ui.doneSource, viewModel)
                    }
                }
            }
        }
        item { UnplannedPanel(board, lists.unplannedDone) }
    }
}

@Composable
private fun LogColumn(
    board: Board,
    rows: List<Int>,
    planned: Boolean,
    mains: Int,
    mainOnly: Boolean,
    source: Int,
    viewModel: RekaViewModel,
    modifier: Modifier = Modifier,
) {
    Surface(modifier.fillMaxWidth(), shape = RoundedCornerShape(22.dp), color = MaterialTheme.colorScheme.surface) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(if (planned) "TODO" else "DONE", style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
                Text("${rows.size}", style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.primary)
                TextButton(onClick = { viewModel.openEditor(Editor.Journal(planned, -1, -1, false)) }) {
                    Icon(Icons.Filled.Add, contentDescription = null)
                    Text(if (planned) "Запланировать" else "Записать факт")
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (planned) {
                    FilterChip(selected = !mainOnly, onClick = { viewModel.setMainOnly(false) }, label = { Text("Все") })
                    FilterChip(
                        selected = mainOnly,
                        onClick = { viewModel.setMainOnly(!mainOnly) },
                        label = { Text("⭐️ ГЛАВНОЕ · $mains/$MAIN_TASK_CAP") },
                    )
                } else {
                    listOf("Все", "Вне плана", "Из плана").forEachIndexed { index, label ->
                        FilterChip(
                            selected = source == index,
                            onClick = { viewModel.setDoneSource(index) },
                            label = { Text(label) },
                        )
                    }
                }
            }
            if (rows.isEmpty()) {
                EmptyLine(if (planned && mainOnly) Copy.EmptyMain else if (planned) Copy.EmptyTodo else Copy.EmptyDone)
            } else {
                BoardQueries.group(board, rows).forEach { (direction, items) ->
                    DirectionGroup(board, direction, items, planned, viewModel)
                }
            }
        }
    }
}

@Composable
private fun DirectionGroup(
    board: Board,
    direction: Int,
    items: List<Int>,
    planned: Boolean,
    viewModel: RekaViewModel,
) {
    val tone = if (direction >= 0) Palette.tone(board.directions[direction].color) else Palette.unbound
    val dark = isSystemInDarkTheme()
    val name = if (direction >= 0) board.directions[direction].name else "Без направления"
    val icon = if (direction >= 0) board.directions[direction].icon else "list"
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .padding(bottom = 4.dp),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(12.dp))
                .then(Modifier)
                .padding(horizontal = 4.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Surface(color = tone.wash(dark), shape = RoundedCornerShape(12.dp), modifier = Modifier.fillMaxWidth()) {
                Row(Modifier.padding(horizontal = 12.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(iconFor(icon), contentDescription = null, tint = tone.ink(dark))
                    Text(name, style = MaterialTheme.typography.titleSmall, color = tone.ink(dark), modifier = Modifier.padding(start = 8.dp).weight(1f))
                    Text("${items.size}", color = tone.ink(dark))
                }
            }
        }
        items.forEach { index ->
            EntryRow(board, index, board.entries[index], planned, viewModel)
        }
    }
}

@Composable
private fun EntryRow(board: Board, index: Int, entry: JournalEntry, planned: Boolean, viewModel: RekaViewModel) {
    val activity = board.activities.getOrNull(entry.activity)?.name
    Row(Modifier.fillMaxWidth().heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically) {
        if (planned) {
            IconButton(onClick = { viewModel.toggleCheck(index) }) {
                if (entry.doneOn != null) {
                    Icon(Icons.Filled.Check, contentDescription = "Отменить выполнение", tint = MaterialTheme.colorScheme.primary)
                } else {
                    Icon(Icons.Outlined.Circle, contentDescription = "Выполнить", tint = MaterialTheme.colorScheme.outline)
                }
            }
        } else {
            Box(Modifier.size(48.dp), contentAlignment = Alignment.Center) {
                if (entry.planWeek != null) {
                    Icon(Icons.Filled.Check, contentDescription = "Из плана", tint = MaterialTheme.colorScheme.primary)
                } else {
                    Box(Modifier.size(8.dp).clip(CircleShape).then(Modifier).align(Alignment.Center)) {
                        Surface(Modifier.size(8.dp), shape = CircleShape, color = MaterialTheme.colorScheme.outline) {}
                    }
                }
            }
        }
        if (entry.emoji.isNotBlank()) {
            Text(entry.emoji, style = MaterialTheme.typography.titleLarge, modifier = Modifier.padding(end = 8.dp))
        }
        Column(
            Modifier
                .weight(1f)
                .clickable { viewModel.openEditor(Editor.Journal(entry.planWeek != null, entry.activity, index, false)) }
                .padding(vertical = 8.dp),
        ) {
            Text(entry.text, style = MaterialTheme.typography.bodyLarge)
            val bits = listOfNotNull(
                if (!planned) entry.doneOn?.let(RuDates::dayMonth) else entry.doneOn?.let { "Готово ${RuDates.dayMonth(it)}" },
                activity,
            )
            if (bits.isNotEmpty()) {
                Text(bits.joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        if (planned) {
            IconButton(onClick = { viewModel.toggleStar(index) }) {
                Icon(
                    if (entry.main) Icons.Filled.Star else Icons.Filled.StarBorder,
                    contentDescription = if (entry.main) "Убрать из главных" else "Сделать главной",
                    tint = if (entry.main) Color(0xFFC4922A) else MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        } else {
            Text(
                if (entry.planWeek != null) "Из плана" else "Вне плана",
                style = MaterialTheme.typography.labelMedium,
                color = if (entry.planWeek != null) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.End,
                modifier = Modifier.padding(start = 8.dp),
            )
        }
    }
}

@Composable
private fun UnplannedPanel(board: Board, rows: List<Int>) {
    Surface(shape = RoundedCornerShape(22.dp), color = MaterialTheme.colorScheme.surface, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Что появилось вне плана", style = MaterialTheme.typography.titleLarge)
            if (rows.isEmpty()) {
                Text(Copy.NoUnplanned, color = MaterialTheme.colorScheme.onSurfaceVariant)
            } else {
                Text(Copy.UnplannedLead, color = MaterialTheme.colorScheme.onSurfaceVariant)
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(BoardQueries.group(board, rows)) { (direction, items) ->
                        val tone = if (direction >= 0) Palette.tone(board.directions[direction].color) else Palette.unbound
                        val name = if (direction >= 0) board.directions[direction].name else "Без направления"
                        val dark = isSystemInDarkTheme()
                        Surface(color = tone.wash(dark), shape = RoundedCornerShape(50)) {
                            Text(
                                "$name · ${items.size}",
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                                color = tone.ink(dark),
                            )
                        }
                    }
                }
            }
        }
    }
}
