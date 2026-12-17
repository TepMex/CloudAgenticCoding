package com.tepmex.konturdnya.ui.settings

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.tepmex.konturdnya.domain.ValueNameCheck
import com.tepmex.konturdnya.domain.ValueRef
import kotlinx.coroutines.launch

@Composable
fun SettingsScreen(
    values: List<ValueRef>,
    hasJournals: Boolean,
    onBack: () -> Unit,
    onAddValue: suspend (String) -> ValueNameCheck,
    onRenameValue: suspend (Long, String) -> ValueNameCheck,
    onDeleteValue: (Long) -> Unit,
    onCopyAll: () -> Unit,
    onExport: () -> Unit,
    onSignOut: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val scope = rememberCoroutineScope()
    var draft by remember { mutableStateOf("") }
    var draftError by remember { mutableStateOf<String?>(null) }
    var renaming by remember { mutableStateOf<ValueRef?>(null) }
    var renameText by remember { mutableStateOf("") }
    var renameError by remember { mutableStateOf<String?>(null) }
    var deleting by remember { mutableStateOf<ValueRef?>(null) }

    Column(
        modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(bottom = 24.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Назад")
            }
            Text("Настройки", style = MaterialTheme.typography.titleLarge)
        }
        Text(
            "Ценности",
            style = MaterialTheme.typography.titleMedium,
            modifier = Modifier.padding(start = 16.dp, top = 12.dp, end = 16.dp),
        )
        Text(
            "Их можно отметить у занятия: ни одной, одну или несколько.",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp),
        )
        values.forEach { value ->
            Row(
                Modifier
                    .fillMaxWidth()
                    .padding(start = 16.dp, end = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                TextButton(
                    onClick = {
                        renaming = value
                        renameText = value.name
                        renameError = null
                    },
                    modifier = Modifier.weight(1f),
                ) {
                    Text(value.name, modifier = Modifier.fillMaxWidth())
                }
                IconButton(onClick = { deleting = value }) {
                    Icon(Icons.Outlined.Delete, contentDescription = "Удалить ${value.name}")
                }
            }
        }
        OutlinedTextField(
            value = draft,
            onValueChange = {
                draft = it
                draftError = null
            },
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 8.dp),
            singleLine = true,
            label = { Text("Новая ценность") },
            supportingText = draftError?.let { message -> { Text(message) } },
            isError = draftError != null,
        )
        Button(
            onClick = {
                scope.launch {
                    when (val result = onAddValue(draft)) {
                        is ValueNameCheck.Ok -> {
                            draft = ""
                            draftError = null
                        }
                        ValueNameCheck.Blank -> draftError = "Введите название"
                        ValueNameCheck.Duplicate -> draftError = "Такая ценность уже есть"
                        ValueNameCheck.TooLong -> draftError = "Слишком длинное название"
                    }
                }
            },
            modifier = Modifier.padding(horizontal = 16.dp),
            enabled = draft.isNotBlank(),
        ) {
            Text("Добавить")
        }

        HorizontalDivider(Modifier.padding(vertical = 20.dp))
        Text(
            "Журналы",
            style = MaterialTheme.typography.titleMedium,
            modifier = Modifier.padding(horizontal = 16.dp),
        )
        Button(
            onClick = onCopyAll,
            enabled = hasJournals,
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 8.dp),
        ) {
            Text("Скопировать все журналы")
        }
        OutlinedButton(
            onClick = onExport,
            enabled = hasJournals,
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp),
        ) {
            Text("Экспортировать Markdown")
        }

        HorizontalDivider(Modifier.padding(vertical = 20.dp))
        TextButton(onClick = onSignOut, modifier = Modifier.padding(horizontal = 8.dp)) {
            Text("Выйти из Xiaomi")
        }
    }

    renaming?.let { value ->
        AlertDialog(
            onDismissRequest = { renaming = null },
            title = { Text("Переименовать") },
            text = {
                OutlinedTextField(
                    value = renameText,
                    onValueChange = {
                        renameText = it
                        renameError = null
                    },
                    singleLine = true,
                    isError = renameError != null,
                    supportingText = renameError?.let { message -> { Text(message) } },
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    scope.launch {
                        when (val result = onRenameValue(value.id, renameText)) {
                            is ValueNameCheck.Ok -> renaming = null
                            ValueNameCheck.Blank -> renameError = "Введите название"
                            ValueNameCheck.Duplicate -> renameError = "Такая ценность уже есть"
                            ValueNameCheck.TooLong -> renameError = "Слишком длинное название"
                        }
                    }
                }) { Text("Сохранить") }
            },
            dismissButton = {
                TextButton(onClick = { renaming = null }) { Text("Отмена") }
            },
        )
    }

    deleting?.let { value ->
        AlertDialog(
            onDismissRequest = { deleting = null },
            title = { Text("Удалить «${value.name}»?") },
            text = { Text("Ценность исчезнет из всех дней.") },
            confirmButton = {
                TextButton(onClick = {
                    onDeleteValue(value.id)
                    deleting = null
                }) { Text("Удалить") }
            },
            dismissButton = {
                TextButton(onClick = { deleting = null }) { Text("Отмена") }
            },
        )
    }
}
