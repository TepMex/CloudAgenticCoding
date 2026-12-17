package com.tepmex.reka.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.layout.boundsInRoot
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.tepmex.reka.domain.Board
import com.tepmex.reka.domain.BoardQueries
import com.tepmex.reka.domain.Focus
import com.tepmex.reka.domain.Palette
import com.tepmex.reka.domain.Ribbon
import com.tepmex.reka.domain.RuHyphen

@Composable
fun MapScreen(board: Board, ui: UiState, viewModel: RekaViewModel, modifier: Modifier = Modifier) {
    val focus = ui.focus
    val week = ui.week
    val weekOnly = ui.weekLinksOnly
    val ribbons = BoardQueries.ribbons(board, week, weekOnly, focus)
    val pulse = BoardQueries.pulse(board, week)
    LazyColumn(
        modifier = modifier.fillMaxWidth(),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 12.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                Text("Карта активности", style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
                TextButton(onClick = {
                    val hint = (focus as? Focus.Direction)?.index ?: -1
                    viewModel.openEditor(Editor.ActivityCard(-1, hint))
                }) {
                    Icon(Icons.Filled.Add, contentDescription = null)
                    Text("Активность")
                }
            }
        }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilterChip(selected = !weekOnly, onClick = { viewModel.setWeekLinks(false) }, label = { Text("Все связи") })
                FilterChip(selected = weekOnly, onClick = { viewModel.setWeekLinks(true) }, label = { Text("За неделю") })
            }
        }
        if (weekOnly) {
            item {
                WeekPager(week, viewModel::shiftWeek, viewModel::currentWeek)
                Text(
                    "Записей DONE ${pulse.done} · Вне плана ${pulse.unplanned} · Без связи с ценностями ${pulse.unlinked}",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
        item {
            BoxWithConstraints(Modifier.fillMaxWidth()) {
                val sideBySide = maxWidth >= 840.dp
                if (sideBySide) {
                    Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                        FlowMap(
                            board = board,
                            ribbons = ribbons,
                            weekOnly = weekOnly,
                            week = week,
                            focus = focus,
                            onValue = { viewModel.select(Focus.Value(it)) },
                            onDirection = { viewModel.select(Focus.Direction(it)) },
                            onEditValue = { viewModel.editNode(Focus.Value(it)) },
                            onEditDirection = { viewModel.editNode(Focus.Direction(it)) },
                            onAddValue = { viewModel.openEditor(Editor.ValueNode(-1)) },
                            onAddDirection = { viewModel.openEditor(Editor.DirectionNode(-1)) },
                            modifier = Modifier.weight(1.2f),
                        )
                        DetailCard(board, ui, viewModel, Modifier.weight(0.8f))
                    }
                } else {
                    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        FlowMap(
                            board = board,
                            ribbons = ribbons,
                            weekOnly = weekOnly,
                            week = week,
                            focus = focus,
                            onValue = { viewModel.select(Focus.Value(it)) },
                            onDirection = { viewModel.select(Focus.Direction(it)) },
                            onEditValue = { viewModel.editNode(Focus.Value(it)) },
                            onEditDirection = { viewModel.editNode(Focus.Direction(it)) },
                            onAddValue = { viewModel.openEditor(Editor.ValueNode(-1)) },
                            onAddDirection = { viewModel.openEditor(Editor.DirectionNode(-1)) },
                        )
                        DetailCard(board, ui, viewModel)
                    }
                }
            }
        }
    }
}

@Composable
private fun FlowMap(
    board: Board,
    ribbons: List<Ribbon>,
    weekOnly: Boolean,
    week: java.time.LocalDate,
    focus: Focus,
    onValue: (Int) -> Unit,
    onDirection: (Int) -> Unit,
    onEditValue: (Int) -> Unit,
    onEditDirection: (Int) -> Unit,
    onAddValue: () -> Unit,
    onAddDirection: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val valueBounds = remember { mutableStateMapOf<Int, Rect>() }
    val directionBounds = remember { mutableStateMapOf<Int, Rect>() }
    var origin by remember { mutableStateOf(Offset.Zero) }
    Box(modifier.fillMaxWidth().onGloballyPositioned { origin = it.boundsInRoot().topLeft }) {
        Canvas(Modifier.matchParentSize()) {
            val ordered = ribbons.sortedBy { it.active }
            for (ribbon in ordered) {
                val from = valueBounds[ribbon.value] ?: continue
                val to = directionBounds[ribbon.direction] ?: continue
                if (ribbon.valueSlots <= 0 || ribbon.directionSlots <= 0) continue
                val left = Rect(
                    from.left - origin.x,
                    from.top - origin.y,
                    from.right - origin.x,
                    from.bottom - origin.y,
                )
                val right = Rect(
                    to.left - origin.x,
                    to.top - origin.y,
                    to.right - origin.x,
                    to.bottom - origin.y,
                )
                val bandIn = left.height / ribbon.valueSlots
                val bandOut = right.height / ribbon.directionSlots
                val y = left.top + bandIn * ribbon.valueSlot
                val z = right.top + bandOut * ribbon.directionSlot
                val x1 = left.right
                val x2 = right.left
                val dx = (x2 - x1) * 0.5f
                val path = Path().apply {
                    moveTo(x1, y)
                    cubicTo(x1 + dx, y, x2 - dx, z, x2, z)
                    lineTo(x2, z + bandOut)
                    cubicTo(x2 - dx, z + bandOut, x1 + dx, y + bandIn, x1, y + bandIn)
                    close()
                }
                val start = Color(Palette.tone(ribbon.value).ink)
                val end = Color(Palette.tone(ribbon.directionColor).ink)
                drawPath(
                    path = path,
                    brush = Brush.linearGradient(
                        0f to start,
                        0.33f to start,
                        0.78f to end,
                        1f to end,
                        start = Offset(x1, 0f),
                        end = Offset(x2, 0f),
                    ),
                    alpha = if (ribbon.active) 0.74f else 0.21f,
                )
            }
        }
        val headerHeights = remember { mutableStateMapOf<Int, Int>() }
        val headerMin = headerHeights.values.maxOrNull() ?: 0
        val headerMinDp = with(LocalDensity.current) { headerMin.toDp() }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(20.dp)) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Box(Modifier.fillMaxWidth().heightIn(min = headerMinDp)) {
                    Header(
                        "Ценности",
                        onAddValue,
                        "Добавить ценность",
                        Modifier.onSizeChanged { size ->
                            if (headerHeights[0] != size.height) headerHeights[0] = size.height
                        },
                    )
                }
                board.values.forEachIndexed { index, value ->
                    NodeFace(
                        name = value.name,
                        icon = value.icon,
                        tone = Palette.tone(index),
                        selected = focus is Focus.Value && focus.index == index,
                        dimmed = BoardQueries.valueDimmed(board, index, week, weekOnly),
                        subtitle = null,
                        onClick = { onValue(index) },
                        onLongClick = { onEditValue(index) },
                        modifier = Modifier.onGloballyPositioned { valueBounds[index] = it.boundsInRoot() },
                    )
                }
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Box(Modifier.fillMaxWidth().heightIn(min = headerMinDp)) {
                    Header(
                        "Направления",
                        onAddDirection,
                        "Добавить направление",
                        Modifier.onSizeChanged { size ->
                            if (headerHeights[1] != size.height) headerHeights[1] = size.height
                        },
                    )
                }
                board.directions.forEachIndexed { index, direction ->
                    val names = board.activities.filter { it.direction == index }.joinToString(" · ") { it.name }
                    NodeFace(
                        name = direction.name,
                        icon = direction.icon,
                        tone = Palette.tone(direction.color),
                        selected = focus is Focus.Direction && focus.index == index,
                        dimmed = BoardQueries.directionDimmed(board, index, week, weekOnly),
                        subtitle = names.ifBlank { "Нет активностей" },
                        onClick = { onDirection(index) },
                        onLongClick = { onEditDirection(index) },
                        modifier = Modifier.onGloballyPositioned { directionBounds[index] = it.boundsInRoot() },
                    )
                }
            }
        }
    }
}

@Composable
private fun Header(title: String, onAdd: () -> Unit, description: String, modifier: Modifier = Modifier) {
    Row(modifier, verticalAlignment = Alignment.CenterVertically) {
        Text(
            RuHyphen.mark(title),
            style = MaterialTheme.typography.labelLarge.syllableWrap(),
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f),
        )
        androidx.compose.material3.IconButton(onClick = onAdd) {
            Icon(Icons.Filled.Add, contentDescription = description)
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun DetailCard(board: Board, ui: UiState, viewModel: RekaViewModel, modifier: Modifier = Modifier) {
    val focus = ui.focus
    val direction = focus is Focus.Direction
    val index = when (focus) {
        is Focus.Direction -> focus.index
        is Focus.Value -> focus.index
    }
    val title = when (focus) {
        is Focus.Direction -> board.directions.getOrNull(index)?.name
        is Focus.Value -> board.values.getOrNull(index)?.name
    } ?: return
    val tone = when (focus) {
        is Focus.Direction -> Palette.tone(board.directions[index].color)
        is Focus.Value -> Palette.tone(index)
    }
    val ids = BoardQueries.detailActivities(board, focus, ui.week, ui.weekLinksOnly)
    val links = if (direction) BoardQueries.links(board, index, ui.week, ui.weekLinksOnly) else emptyList()
    Surface(modifier.fillMaxWidth(), shape = androidx.compose.foundation.shape.RoundedCornerShape(22.dp), color = MaterialTheme.colorScheme.surface) {
        Column {
            HillHeader(
                tone = tone,
                label = if (direction) "Направление" else "Ценность",
                title = title,
                onEdit = {
                    viewModel.openEditor(if (direction) Editor.DirectionNode(index) else Editor.ValueNode(index))
                },
            )
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (direction && links.isNotEmpty()) {
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        links.forEach { value ->
                            val node = board.values[value]
                            FilterChip(
                                selected = false,
                                onClick = { viewModel.select(Focus.Value(value)) },
                                label = { Text(node.name) },
                                leadingIcon = { Icon(iconFor(node.icon), contentDescription = null) },
                            )
                        }
                    }
                }
                Text(
                    if (ui.weekLinksOnly) "Текущие шаги по занятиям из DONE" else "Минимальные действия",
                    style = MaterialTheme.typography.labelLarge,
                )
                if (ids.isEmpty()) {
                    EmptyLine(if (ui.weekLinksOnly) Copy.EmptyWeekActions else Copy.EmptyActions)
                } else {
                    ids.forEach { activity ->
                        ActivityBlock(
                            board = board,
                            index = activity,
                            showDirection = !direction,
                            onEdit = { viewModel.openEditor(Editor.ActivityCard(activity, -1)) },
                            onTodo = { viewModel.openEditor(Editor.Journal(true, activity, -1, false)) },
                            onDone = { viewModel.openEditor(Editor.Journal(false, activity, -1, false)) },
                        )
                    }
                }
                TextButton(onClick = {
                    val hint = if (direction) index else -1
                    viewModel.openEditor(Editor.ActivityCard(-1, hint))
                }) {
                    Icon(Icons.Filled.Add, contentDescription = null)
                    Text("Добавить активность")
                }
            }
        }
    }
}
