package com.tepmex.reka.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Edit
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
import androidx.compose.ui.unit.dp
import com.tepmex.reka.domain.Board
import com.tepmex.reka.domain.Focus

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ActivitiesScreen(board: Board, viewModel: RekaViewModel, modifier: Modifier = Modifier) {
    LazyColumn(
        modifier = modifier.fillMaxWidth(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                Text("Все активности", style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
                TextButton(onClick = { viewModel.openEditor(Editor.ActivityCard(-1, -1)) }) {
                    Icon(Icons.Filled.Add, contentDescription = null)
                    Text("Активность")
                }
            }
        }
        itemsIndexed(board.directions, key = { index, _ -> index }) { index, direction ->
            val cards = board.activities.indices.filter { board.activities[it].direction == index }
            Surface(shape = androidx.compose.foundation.shape.RoundedCornerShape(22.dp), color = MaterialTheme.colorScheme.surface) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(direction.name, style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
                        IconButton(onClick = { viewModel.openEditor(Editor.DirectionNode(index)) }) {
                            Icon(Icons.Filled.Edit, contentDescription = "Изменить направление")
                        }
                    }
                    if (cards.isEmpty()) {
                        EmptyLine(Copy.EmptyActions)
                    } else {
                        cards.forEach { activity ->
                            ActivityBlock(
                                board = board,
                                index = activity,
                                showDirection = false,
                                onEdit = { viewModel.openEditor(Editor.ActivityCard(activity, index)) },
                                onTodo = { viewModel.openEditor(Editor.Journal(true, activity, -1, false)) },
                                onDone = { viewModel.openEditor(Editor.Journal(false, activity, -1, false)) },
                            )
                            val values = board.activities[activity].values
                            if (values.isNotEmpty()) {
                                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    values.forEach { value ->
                                        val node = board.values.getOrNull(value) ?: return@forEach
                                        FilterChip(
                                            selected = false,
                                            onClick = { viewModel.select(Focus.Value(value), openMap = true) },
                                            label = { Text(node.name) },
                                        )
                                    }
                                }
                            }
                        }
                    }
                    TextButton(onClick = { viewModel.openEditor(Editor.ActivityCard(-1, index)) }) {
                        Icon(Icons.Filled.Add, contentDescription = null)
                        Text("Добавить активность")
                    }
                }
            }
        }
    }
}
