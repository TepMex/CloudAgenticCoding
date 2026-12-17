package com.tepmex.konturdnya.ui.journal

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import com.tepmex.konturdnya.domain.ActivityCatalog
import com.tepmex.konturdnya.domain.ActivityCommit
import com.tepmex.konturdnya.domain.NameRules
import com.tepmex.konturdnya.domain.ValueRef

@Composable
fun ActivityPickerDialog(
    current: String,
    activities: List<String>,
    onPick: (String) -> Unit,
    onDismiss: () -> Unit,
) {
    var query by remember { mutableStateOf("") }
    val suggestions = ActivityCatalog.suggestions(query, activities)
    val commit = ActivityCatalog.resolve(query, activities)
    val tooLong = NameRules.normalize(query).length > ActivityCatalog.MAX_LENGTH
    Dialog(onDismissRequest = onDismiss) {
        Surface(
            shape = MaterialTheme.shapes.large,
            color = MaterialTheme.colorScheme.surface,
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(max = 520.dp),
        ) {
            Column(Modifier.padding(16.dp)) {
                Text("Занятие", style = MaterialTheme.typography.titleLarge)
                if (current.isNotBlank()) {
                    Text(
                        "Сейчас: $current",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(top = 4.dp),
                    )
                }
                OutlinedTextField(
                    value = query,
                    onValueChange = { query = it },
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 12.dp),
                    singleLine = true,
                    placeholder = { Text("Поиск или новое занятие") },
                )
                if (tooLong) {
                    Text(
                        "Слишком длинное название",
                        color = MaterialTheme.colorScheme.error,
                        style = MaterialTheme.typography.bodyMedium,
                        modifier = Modifier.padding(top = 6.dp),
                    )
                }
                LazyColumn(
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 120.dp, max = 280.dp)
                        .padding(top = 8.dp),
                ) {
                    if (commit is ActivityCommit.Keep && commit.created) {
                        item(key = "add") {
                            TextButton(
                                onClick = { onPick(commit.name) },
                                modifier = Modifier.fillMaxWidth(),
                            ) {
                                Text("Добавить «${commit.name}»", modifier = Modifier.fillMaxWidth())
                            }
                        }
                    }
                    items(suggestions, key = { it }) { name ->
                        TextButton(
                            onClick = { onPick(name) },
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Text(name, modifier = Modifier.fillMaxWidth())
                        }
                    }
                    if (suggestions.isEmpty() && commit !is ActivityCommit.Keep) {
                        item(key = "empty") {
                            Text(
                                if (query.isBlank()) {
                                    "Справочник пока пуст. Введите занятие."
                                } else {
                                    "Ничего не найдено."
                                },
                                modifier = Modifier.padding(12.dp),
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                }
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    if (current.isNotBlank()) {
                        TextButton(onClick = { onPick("") }) { Text("Очистить") }
                    }
                    TextButton(onClick = onDismiss, modifier = Modifier.padding(start = 8.dp)) {
                        Text("Закрыть")
                    }
                }
            }
        }
    }
}

@Composable
fun ValuesPickerDialog(
    values: List<ValueRef>,
    selected: Set<Long>,
    onDone: (Set<Long>) -> Unit,
    onDismiss: () -> Unit,
) {
    var chosen by remember(selected) { mutableStateOf(selected) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Ценности") },
        text = {
            if (values.isEmpty()) {
                Text("Добавьте ценности в настройках.")
            } else {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    values.forEach { value ->
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Checkbox(
                                checked = value.id in chosen,
                                onCheckedChange = { checked ->
                                    chosen = if (checked) chosen + value.id else chosen - value.id
                                },
                            )
                            Text(value.name, style = MaterialTheme.typography.bodyLarge)
                        }
                    }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = { onDone(chosen) }, enabled = values.isNotEmpty()) {
                Text("Готово")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Отмена") }
        },
    )
}
