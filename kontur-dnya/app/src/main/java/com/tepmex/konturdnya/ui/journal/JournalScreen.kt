package com.tepmex.konturdnya.ui.journal

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.automirrored.outlined.Label
import androidx.compose.material.icons.outlined.ContentCopy
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.Sync
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.tepmex.konturdnya.domain.SlotRow
import com.tepmex.konturdnya.ui.JournalUiState

private sealed interface Picker {
    data class Activity(val index: Int) : Picker
    data class Values(val index: Int) : Picker
}

@Composable
fun JournalScreen(
    state: JournalUiState,
    onShowDate: (String) -> Unit,
    onSync: () -> Unit,
    onOpenSettings: () -> Unit,
    onCopyDay: () -> Unit,
    onActivity: (index: Int, name: String) -> Unit,
    onValues: (index: Int, ids: Set<Long>) -> Unit,
    modifier: Modifier = Modifier,
) {
    var picker by remember { mutableStateOf<String?>(null) }
    val open = decodePicker(picker)
    Column(modifier.fillMaxSize()) {
        JournalHeader(
            state = state,
            onShowDate = onShowDate,
            onSync = onSync,
            onOpenSettings = onOpenSettings,
            onCopyDay = onCopyDay,
        )
        if (!state.editable && state.hasDay) {
            Text(
                text = "Архив. Этот день нельзя править.",
                modifier = Modifier
                    .fillMaxWidth()
                    .background(MaterialTheme.colorScheme.surfaceVariant)
                    .padding(horizontal = 16.dp, vertical = 8.dp),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        when {
            state.loading && !state.hasDay -> {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator()
                }
            }
            !state.hasDay -> {
                Column(
                    Modifier
                        .fillMaxSize()
                        .padding(24.dp),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text(
                        "Нет синхронизированного дня",
                        style = MaterialTheme.typography.titleLarge,
                        textAlign = TextAlign.Center,
                    )
                    Text(
                        "Синхронизируйте пробуждение с Mi Fitness. В журнале появятся первые 16 часов, по 15 минут.",
                        modifier = Modifier.padding(top = 8.dp),
                        style = MaterialTheme.typography.bodyLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.Center,
                    )
                }
            }
            else -> {
                LazyColumn(
                    modifier = Modifier
                        .fillMaxSize()
                        .alpha(if (state.editable) 1f else 0.78f),
                ) {
                    items(state.rows, key = { it.index }) { row ->
                        if (row.index % 16 == 0) {
                            val start = row.index / 4
                            Text(
                                text = "$start–${start + 4} ч после пробуждения",
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f))
                                    .padding(horizontal = 16.dp, vertical = 6.dp),
                                style = MaterialTheme.typography.labelLarge,
                                color = MaterialTheme.colorScheme.primary,
                            )
                        }
                        SlotLine(
                            row = row,
                            editable = state.editable,
                            onActivity = { picker = "a:${row.index}" },
                            onValues = { picker = "v:${row.index}" },
                        )
                        HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = if (row.index % 4 == 3) 0.9f else 0.4f))
                    }
                }
            }
        }
    }

    when (val current = open) {
        is Picker.Activity -> {
            val row = state.rows.firstOrNull { it.index == current.index }
            if (row != null) {
                ActivityPickerDialog(
                    current = row.activity,
                    activities = state.activities,
                    onPick = { name ->
                        picker = null
                        onActivity(row.index, name)
                    },
                    onDismiss = { picker = null },
                )
            }
        }
        is Picker.Values -> {
            val row = state.rows.firstOrNull { it.index == current.index }
            if (row != null) {
                ValuesPickerDialog(
                    values = state.values,
                    selected = row.valueIds,
                    onDone = { ids ->
                        picker = null
                        onValues(row.index, ids)
                    },
                    onDismiss = { picker = null },
                )
            }
        }
        null -> Unit
    }
}

@Composable
private fun JournalHeader(
    state: JournalUiState,
    onShowDate: (String) -> Unit,
    onSync: () -> Unit,
    onOpenSettings: () -> Unit,
    onCopyDay: () -> Unit,
) {
    Column(Modifier.fillMaxWidth().padding(start = 4.dp, end = 4.dp, top = 4.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconButton(
                onClick = { state.olderDate?.let(onShowDate) },
                enabled = state.olderDate != null,
            ) {
                Icon(Icons.AutoMirrored.Filled.KeyboardArrowLeft, contentDescription = "Предыдущий день")
            }
            Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                Text(
                    text = state.dateLabel.ifBlank { "Контур дня" },
                    style = MaterialTheme.typography.titleLarge,
                    textAlign = TextAlign.Center,
                )
                if (state.wakeLabel.isNotBlank()) {
                    Text(
                        text = state.wakeLabel,
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.Center,
                    )
                }
            }
            IconButton(
                onClick = { state.newerDate?.let(onShowDate) },
                enabled = state.newerDate != null,
            ) {
                Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = "Следующий день")
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End, verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = onCopyDay, enabled = state.hasDay) {
                Icon(Icons.Outlined.ContentCopy, contentDescription = "Скопировать день")
            }
            IconButton(onClick = onSync, enabled = !state.syncing) {
                if (state.syncing) {
                    CircularProgressIndicator(strokeWidth = 2.dp, modifier = Modifier.size(22.dp))
                } else {
                    Icon(Icons.Outlined.Sync, contentDescription = "Синхронизировать пробуждение")
                }
            }
            IconButton(onClick = onOpenSettings) {
                Icon(Icons.Outlined.Settings, contentDescription = "Настройки")
            }
        }
    }
}

@Composable
private fun SlotLine(
    row: SlotRow,
    editable: Boolean,
    onActivity: () -> Unit,
    onValues: () -> Unit,
) {
    Row(
        Modifier
            .fillMaxWidth()
            .padding(horizontal = 8.dp, vertical = 2.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            text = row.timeLabel,
            modifier = Modifier.width(56.dp),
            fontFamily = FontFamily.Monospace,
            style = MaterialTheme.typography.bodyLarge,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Column(
            Modifier
                .weight(1f)
                .clickable(enabled = editable, onClick = onActivity)
                .padding(vertical = 8.dp, horizontal = 4.dp),
        ) {
            Text(
                text = row.activity.ifBlank { if (editable) "Занятие" else "—" },
                style = MaterialTheme.typography.bodyLarge,
                color = if (row.activity.isBlank()) {
                    MaterialTheme.colorScheme.onSurfaceVariant
                } else {
                    MaterialTheme.colorScheme.onSurface
                },
            )
            if (row.valueLabel.isNotBlank()) {
                Text(
                    text = row.valueLabel,
                    style = MaterialTheme.typography.labelSmall,
                    color = MaterialTheme.colorScheme.primary,
                    modifier = Modifier.padding(top = 2.dp),
                )
            }
        }
        if (editable) {
            IconButton(onClick = onValues) {
                    Icon(
                    Icons.AutoMirrored.Outlined.Label,
                    contentDescription = "Ценности",
                    tint = if (row.valueIds.isEmpty()) {
                        MaterialTheme.colorScheme.onSurfaceVariant
                    } else {
                        MaterialTheme.colorScheme.primary
                    },
                )
            }
        }
    }
}

private fun decodePicker(raw: String?): Picker? {
    if (raw == null) return null
    val index = raw.substringAfter(':').toIntOrNull() ?: return null
    return when {
        raw.startsWith("a:") -> Picker.Activity(index)
        raw.startsWith("v:") -> Picker.Values(index)
        else -> null
    }
}
