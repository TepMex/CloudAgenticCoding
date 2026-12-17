package com.tepmex.reka.ui

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SelectableDates
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import com.tepmex.reka.domain.Board
import com.tepmex.reka.domain.BoardQueries
import com.tepmex.reka.domain.EmojiSuggestions
import com.tepmex.reka.domain.Focus
import com.tepmex.reka.domain.JournalEntry
import com.tepmex.reka.domain.MAIN_TASK_CAP
import com.tepmex.reka.domain.Palette
import com.tepmex.reka.domain.RuDates
import com.tepmex.reka.domain.WeekMath
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset

@Composable
fun EditorHost(
    board: Board,
    ui: UiState,
    today: LocalDate,
    viewModel: RekaViewModel,
    onExport: () -> Unit,
    onImport: () -> Unit,
    version: String,
) {
    when (val editor = ui.editor) {
        is Editor.ValueNode -> ValueEditor(board, editor.index, viewModel)
        is Editor.DirectionNode -> DirectionEditor(board, editor.index, viewModel)
        is Editor.ActivityCard -> ActivityEditor(board, ui, editor, viewModel)
        is Editor.Journal -> JournalEditor(board, ui, editor, today, viewModel)
        Editor.Settings -> SettingsEditor(board, viewModel, onExport, onImport, version)
        Editor.ClearJournal -> ClearEditor(board.demo, viewModel)
        is Editor.ImportPreview -> ImportEditor(editor, viewModel)
        null -> Unit
    }
}

@Composable
private fun ValueEditor(board: Board, index: Int, viewModel: RekaViewModel) {
    val existing = board.values.getOrNull(index)
    var name by remember(index, existing?.name) { mutableStateOf(existing?.name.orEmpty()) }
    var armed by remember(index) { mutableStateOf(false) }
    val busy = existing != null && board.activities.any { index in it.values }
    FormDialog(onDismiss = viewModel::dismissEditor) {
        DialogTitle(if (existing == null) "Добавить ценность" else "Изменить ценность", viewModel::dismissEditor)
        OutlinedTextField(
            value = name,
            onValueChange = { if (it.length <= 35) name = it },
            label = { Text("Название") },
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
        )
        if (busy) Text(Copy.BusyValue, style = MaterialTheme.typography.bodySmall)
        DialogButtons(
            canSave = name.isNotBlank(),
            onDismiss = viewModel::dismissEditor,
            onSave = { viewModel.saveValue(index, name) },
            deleteLabel = if (existing != null && !busy && board.values.size > 1) {
                if (armed) "Точно удалить?" else "Удалить"
            } else {
                null
            },
            onDelete = {
                if (!armed) armed = true else viewModel.deleteValue(index)
            },
        )
    }
}

@Composable
private fun DirectionEditor(board: Board, index: Int, viewModel: RekaViewModel) {
    val existing = board.directions.getOrNull(index)
    var name by remember(index, existing?.name) { mutableStateOf(existing?.name.orEmpty()) }
    var color by remember(index) { mutableStateOf(existing?.color ?: BoardQueries.nextColor(board)) }
    var armed by remember(index) { mutableStateOf(false) }
    val busy = existing != null && board.activities.any { it.direction == index }
    FormDialog(onDismiss = viewModel::dismissEditor) {
        DialogTitle(if (existing == null) "Добавить направление" else "Изменить направление", viewModel::dismissEditor)
        OutlinedTextField(
            value = name,
            onValueChange = { if (it.length <= 35) name = it },
            label = { Text("Название") },
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
        )
        Text("Цвет направления", style = MaterialTheme.typography.labelLarge)
        Row(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
        ) {
            Palette.tones.forEachIndexed { tone, _ ->
                ColorSwatch(Palette.tone(tone), color == tone) { color = tone }
            }
        }
        if (busy) Text(Copy.BusyDirection, style = MaterialTheme.typography.bodySmall)
        DialogButtons(
            canSave = name.isNotBlank(),
            onDismiss = viewModel::dismissEditor,
            onSave = { viewModel.saveDirection(index, name, color) },
            deleteLabel = if (existing != null && !busy && board.directions.size > 1) {
                if (armed) "Точно удалить?" else "Удалить"
            } else {
                null
            },
            onDelete = { if (!armed) armed = true else viewModel.deleteDirection(index) },
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ActivityEditor(board: Board, ui: UiState, editor: Editor.ActivityCard, viewModel: RekaViewModel) {
    val existing = board.activities.getOrNull(editor.index)
    val initialDirection = when {
        existing != null -> existing.direction
        editor.directionHint in board.directions.indices -> editor.directionHint
        ui.focus is Focus.Direction && ui.focus.index in board.directions.indices -> ui.focus.index
        else -> 0
    }
    val initialValues = existing?.values ?: listOfNotNull((ui.focus as? Focus.Value)?.index)
    var name by remember(editor.index) { mutableStateOf(existing?.name.orEmpty()) }
    var action by remember(editor.index) { mutableStateOf(existing?.nextAction.orEmpty()) }
    var resume by remember(editor.index) { mutableStateOf(existing?.resume.orEmpty()) }
    var direction by remember(editor.index) { mutableStateOf(initialDirection) }
    var values by remember(editor.index) { mutableStateOf(initialValues.toSet()) }
    var armed by remember(editor.index) { mutableStateOf(false) }
    val busy = existing != null && board.entries.any { it.activity == editor.index }
    FormDialog(onDismiss = viewModel::dismissEditor) {
        DialogTitle(if (existing == null) "Новая активность" else "Карточка активности", viewModel::dismissEditor)
        OutlinedTextField(
            value = name,
            onValueChange = { if (it.length <= 60) name = it },
            label = { Text("Проект или занятие") },
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
        )
        Text("Направление", style = MaterialTheme.typography.labelLarge)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            board.directions.forEachIndexed { index, node ->
                FilterChip(selected = direction == index, onClick = { direction = index }, label = { Text(node.name) })
            }
        }
        OutlinedTextField(
            value = action,
            onValueChange = { if (it.length <= 250) action = it },
            label = { Text("Минимальное действие") },
            placeholder = { Text("С чего можно начать прямо сейчас?") },
            modifier = Modifier.fillMaxWidth(),
            minLines = 2,
        )
        OutlinedTextField(
            value = resume,
            onValueChange = { if (it.length <= 800) resume = it },
            label = { Text("Где остановился") },
            placeholder = { Text("Что уже сделано и откуда продолжить?") },
            modifier = Modifier.fillMaxWidth(),
            minLines = 2,
        )
        Text("Ценности", style = MaterialTheme.typography.labelLarge)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            board.values.forEachIndexed { index, node ->
                FilterChip(
                    selected = index in values,
                    onClick = { values = if (index in values) values - index else values + index },
                    label = { Text(node.name) },
                )
            }
        }
        if (busy) Text(Copy.DeleteKeepsRows, style = MaterialTheme.typography.bodySmall)
        DialogButtons(
            canSave = name.isNotBlank() && action.isNotBlank(),
            onDismiss = viewModel::dismissEditor,
            onSave = { viewModel.saveActivity(editor.index, name, direction, action, resume, values.toList()) },
            deleteLabel = if (existing != null) if (armed) "Точно удалить?" else "Удалить" else null,
            onDelete = { if (!armed) armed = true else viewModel.deleteActivity(editor.index) },
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
private fun JournalEditor(
    board: Board,
    ui: UiState,
    editor: Editor.Journal,
    today: LocalDate,
    viewModel: RekaViewModel,
) {
    val existing = board.entries.getOrNull(editor.index)
    val seedActivity = existing?.activity ?: editor.activityHint
    val seedCard = board.activities.getOrNull(seedActivity)
    var text by remember(editor.index, editor.activityHint) {
        mutableStateOf(existing?.text ?: seedCard?.nextAction.orEmpty())
    }
    var emoji by remember(editor.index) { mutableStateOf(existing?.emoji.orEmpty()) }
    var activity by remember(editor.index, editor.activityHint) { mutableStateOf(if (seedCard == null) -1 else seedActivity) }
    var planDate by remember(editor.index) { mutableStateOf(existing?.planWeek ?: ui.week) }
    var markDone by remember(editor.index) { mutableStateOf(editor.markDone || existing?.doneOn != null) }
    var doneDate by remember(editor.index) { mutableStateOf(existing?.doneOn ?: defaultDone(ui.week, today)) }
    var main by remember(editor.index) {
        mutableStateOf(
            existing?.main ?: (ui.mainOnly && BoardQueries.countMain(board, ui.week) < MAIN_TASK_CAP),
        )
    }
    var picking by remember(editor.index) { mutableStateOf(false) }
    var armed by remember(editor.index) { mutableStateOf(false) }
    val others = BoardQueries.countMain(board, planDate, skip = editor.index)
    val blocked = editor.planned && main && others >= MAIN_TASK_CAP
    val cannotCheck = editor.planned && !main && others >= MAIN_TASK_CAP
    val title = when {
        editor.planned && existing != null -> "Пункт плана"
        editor.planned -> "Добавить в TODO"
        existing != null -> "Запись в DONE"
        else -> "Что получилось сделать?"
    }
    FormDialog(onDismiss = viewModel::dismissEditor) {
        DialogTitle(title, viewModel::dismissEditor)
        OutlinedTextField(
            value = text,
            onValueChange = { if (it.length <= 300) text = it },
            label = { Text(if (editor.planned) "Что планируешь?" else "Запись в журнале") },
            modifier = Modifier.fillMaxWidth(),
            minLines = 2,
        )
        Text("Эмодзи", style = MaterialTheme.typography.labelLarge)
        OutlinedTextField(
            value = emoji,
            onValueChange = { if (it.length <= 40) emoji = it },
            label = { Text("Свой эмодзи") },
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
        )
        FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            EmojiSuggestions.all.forEach { symbol ->
                FilterChip(selected = emoji == symbol, onClick = { emoji = symbol }, label = { Text(symbol) })
            }
            FilterChip(selected = emoji.isEmpty(), onClick = { emoji = "" }, label = { Text("Без эмодзи") })
        }
        TextButton(onClick = { picking = true }, modifier = Modifier.fillMaxWidth()) {
            val chosen = board.activities.getOrNull(activity)
            val direction = chosen?.let { board.directions.getOrNull(it.direction)?.name }
            Text(if (chosen == null) "Без направления" else listOfNotNull(direction, chosen.name).joinToString(" / "))
        }
        if (editor.planned) {
            DateField("Неделя плана · выбери любой день", planDate, { planDate = it }, max = null)
            Text(RuDates.weekRange(planDate), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Checkbox(checked = main, onCheckedChange = { main = it }, enabled = !cannotCheck)
                Text("⭐️ Главная задача недели")
            }
            Text(
                if (others >= MAIN_TASK_CAP) Copy.Cap else "Выбрано ${others + if (main) 1 else 0} из $MAIN_TASK_CAP на эту неделю",
                color = if (others >= MAIN_TASK_CAP) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant,
                style = MaterialTheme.typography.bodySmall,
            )
            Row(verticalAlignment = Alignment.CenterVertically) {
                Checkbox(checked = markDone, onCheckedChange = { markDone = it })
                Text("Выполнено")
            }
        }
        if (!editor.planned || markDone) {
            DateField("Дата выполнения", doneDate.coerceAtMost(today), { doneDate = it }, max = today)
        }
        if (existing?.planWeek != null && existing.doneOn != null) {
            Text(Copy.LinkedDelete, style = MaterialTheme.typography.bodySmall)
        } else if (!editor.planned) {
            Text(Copy.UnplannedHint, style = MaterialTheme.typography.bodySmall)
        }
        DialogButtons(
            canSave = text.isNotBlank() && !blocked,
            onDismiss = viewModel::dismissEditor,
            onSave = {
                viewModel.saveEntry(
                    editor.index,
                    JournalEntry(
                        text = text,
                        activity = activity,
                        planWeek = if (editor.planned) planDate else null,
                        doneOn = if (!editor.planned || markDone) doneDate else null,
                        main = editor.planned && main,
                        emoji = emoji,
                    ),
                )
            },
            deleteLabel = if (existing != null) if (armed) "Точно удалить?" else "Удалить" else null,
            onDelete = { if (!armed) armed = true else viewModel.deleteEntry(editor.index) },
        )
    }
    if (picking) {
        ActivityPicker(board, activity, onDismiss = { picking = false }) { activity = it; picking = false }
    }
}

@Composable
private fun ActivityPicker(board: Board, selected: Int, onDismiss: () -> Unit, onPick: (Int) -> Unit) {
    Dialog(onDismissRequest = onDismiss) {
        Surface(shape = RoundedCornerShape(24.dp)) {
            Column(
                Modifier
                    .heightIn(max = 480.dp)
                    .verticalScroll(rememberScrollState())
                    .padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Text("Активность", style = MaterialTheme.typography.titleLarge)
                TextButton(onClick = { onPick(-1) }, modifier = Modifier.fillMaxWidth()) {
                    Text(if (selected == -1) "Без направления ✓" else "Без направления")
                }
                board.directions.forEachIndexed { direction, node ->
                    val cards = board.activities.indices.filter { board.activities[it].direction == direction }
                    if (cards.isEmpty()) return@forEachIndexed
                    Text(node.name, style = MaterialTheme.typography.labelLarge, modifier = Modifier.padding(top = 8.dp))
                    cards.forEach { index ->
                        TextButton(onClick = { onPick(index) }, modifier = Modifier.fillMaxWidth()) {
                            Text((if (selected == index) "✓ " else "") + board.activities[index].name)
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun DateField(label: String, date: LocalDate, onChange: (LocalDate) -> Unit, max: LocalDate?) {
    var open by remember { mutableStateOf(false) }
    TextButton(onClick = { open = true }, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.fillMaxWidth()) {
            Text(label, style = MaterialTheme.typography.labelMedium)
            Text(RuDates.full(date), style = MaterialTheme.typography.bodyLarge)
        }
    }
    if (open) {
        val state = rememberDatePickerState(
            initialSelectedDateMillis = date.atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli(),
            selectableDates = object : SelectableDates {
                override fun isSelectableDate(utcTimeMillis: Long): Boolean {
                    val day = Instant.ofEpochMilli(utcTimeMillis).atZone(ZoneOffset.UTC).toLocalDate()
                    if (day.year < 1900) return false
                    if (max != null && day.isAfter(max)) return false
                    return true
                }
            },
        )
        DatePickerDialog(
            onDismissRequest = { open = false },
            confirmButton = {
                TextButton(onClick = {
                    state.selectedDateMillis?.let { millis ->
                        onChange(Instant.ofEpochMilli(millis).atZone(ZoneOffset.UTC).toLocalDate())
                    }
                    open = false
                }) { Text("Готово") }
            },
            dismissButton = { TextButton(onClick = { open = false }) { Text("Отмена") } },
        ) { DatePicker(state = state) }
    }
}

@Composable
private fun SettingsEditor(
    board: Board,
    viewModel: RekaViewModel,
    onExport: () -> Unit,
    onImport: () -> Unit,
    version: String,
) {
    FormDialog(onDismiss = viewModel::dismissEditor) {
        DialogTitle("Данные и настройки", viewModel::dismissEditor)
        Text(if (board.demo) Copy.ExampleNote else Copy.Stored)
        Text(Copy.Help, style = MaterialTheme.typography.bodyMedium)
        Text(Copy.Stored, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = onExport) { Text("Экспорт JSON") }
            Button(onClick = onImport) { Text("Импорт JSON") }
        }
        TextButton(onClick = { viewModel.openEditor(Editor.ClearJournal) }) {
            Text(if (board.demo) "Начать свой журнал" else "Очистить журнал")
        }
        Text("РЕКА · $version", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun ClearEditor(demo: Boolean, viewModel: RekaViewModel) {
    FormDialog(onDismiss = viewModel::dismissEditor) {
        DialogTitle(if (demo) "Начать свой журнал?" else "Очистить журнал?", viewModel::dismissEditor)
        Text(
            if (demo) {
                "Все записи TODO и DONE, включая добавленные в примере, будут удалены. Карта, ценности и минимальные действия сохранятся."
            } else {
                "Все записи TODO и DONE будут удалены. Карта, ценности и минимальные действия сохранятся."
            },
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TextButton(onClick = viewModel::dismissEditor) { Text("Отмена") }
            Button(onClick = viewModel::clearJournal) { Text(if (demo) "Очистить журнал" else "Удалить записи") }
        }
    }
}

@Composable
private fun ImportEditor(editor: Editor.ImportPreview, viewModel: RekaViewModel) {
    FormDialog(onDismiss = viewModel::dismissEditor) {
        DialogTitle("Загрузить данные?", viewModel::dismissEditor)
        Text("В файле ${editor.activities} активностей и ${editor.entries} записей. Они заменят текущую карту и журнал.")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TextButton(onClick = viewModel::dismissEditor) { Text("Отмена") }
            Button(onClick = viewModel::confirmImport) { Text("Заменить") }
        }
    }
}

private fun defaultDone(week: LocalDate, today: LocalDate): LocalDate {
    val start = WeekMath.monday(week)
    val end = start.plusDays(6)
    return when {
        start.isAfter(today) -> today
        WeekMath.inWeek(today, start) -> today
        end.isAfter(today) -> today
        else -> end
    }
}
