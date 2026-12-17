package com.tepmex.reka.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.automirrored.filled.MenuBook
import androidx.compose.material.icons.filled.AccountTree
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.Balance
import androidx.compose.material.icons.filled.CalendarMonth
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.ChevronLeft
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Code
import androidx.compose.material.icons.filled.Eco
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Explore
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.Groups
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.StarBorder
import androidx.compose.material.icons.filled.ViewAgenda
import androidx.compose.material.icons.filled.Waves
import androidx.compose.material.icons.filled.WbSunny
import androidx.compose.material.icons.filled.Work
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.Hyphens
import androidx.compose.ui.text.style.LineBreak
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.tepmex.reka.domain.Board
import com.tepmex.reka.domain.Palette
import com.tepmex.reka.domain.RuDates
import com.tepmex.reka.domain.RuHyphen
import com.tepmex.reka.domain.Tone
import java.time.LocalDate

fun iconFor(key: String): ImageVector = when (key) {
    "compass" -> Icons.Filled.Explore
    "shield" -> Icons.Filled.Shield
    "heart" -> Icons.Filled.Favorite
    "sun" -> Icons.Filled.WbSunny
    "spark" -> Icons.Filled.AutoAwesome
    "leaf" -> Icons.Filled.Eco
    "book" -> Icons.AutoMirrored.Filled.MenuBook
    "work" -> Icons.Filled.Work
    "code" -> Icons.Filled.Code
    "people" -> Icons.Filled.Groups
    "home" -> Icons.Filled.Home
    "wave" -> Icons.Filled.Waves
    "list" -> Icons.AutoMirrored.Filled.List
    else -> Icons.Filled.AutoAwesome
}

fun pageIcon(page: Page): ImageVector = when (page) {
    Page.Map -> Icons.Filled.AccountTree
    Page.Activities -> Icons.Filled.ViewAgenda
    Page.Week -> Icons.Filled.CalendarMonth
    Page.Retro -> Icons.Filled.Balance
}

fun Tone.ink(dark: Boolean): Color = if (dark) Color(wash) else Color(ink)

fun Tone.wash(dark: Boolean): Color = if (dark) Color(ink).copy(alpha = 0.34f) else Color(wash)

fun TextStyle.syllableWrap(): TextStyle = copy(
    hyphens = Hyphens.None,
    lineBreak = LineBreak(
        strategy = LineBreak.Strategy.Balanced,
        strictness = LineBreak.Strictness.Normal,
        wordBreak = LineBreak.WordBreak.Default,
    ),
)

@Composable
fun WeekPager(week: LocalDate, onShift: (Long) -> Unit, onToday: () -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        IconButton(onClick = { onShift(-7) }) {
            Icon(Icons.Filled.ChevronLeft, contentDescription = "Предыдущая неделя")
        }
        TextButton(onClick = onToday, modifier = Modifier.weight(1f, fill = false)) {
            Text(RuDates.weekRange(week), style = MaterialTheme.typography.titleMedium)
        }
        IconButton(onClick = { onShift(7) }) {
            Icon(Icons.Filled.ChevronRight, contentDescription = "Следующая неделя")
        }
    }
}

@Composable
fun FormDialog(onDismiss: () -> Unit, content: @Composable ColumnScope.() -> Unit) {
    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false),
    ) {
        Surface(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 24.dp)
                .imePadding(),
            shape = RoundedCornerShape(28.dp),
            color = MaterialTheme.colorScheme.surface,
        ) {
            Column(
                modifier = Modifier
                    .heightIn(max = 680.dp)
                    .verticalScroll(rememberScrollState())
                    .padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
                content = content,
            )
        }
    }
}

@Composable
fun DialogTitle(title: String, onDismiss: () -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(title, style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
        IconButton(onClick = onDismiss) {
            Icon(Icons.Filled.Close, contentDescription = "Закрыть")
        }
    }
}

@Composable
fun DialogButtons(
    canSave: Boolean,
    onDismiss: () -> Unit,
    onSave: () -> Unit,
    deleteLabel: String? = null,
    onDelete: (() -> Unit)? = null,
) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
        if (deleteLabel != null && onDelete != null) {
            TextButton(onClick = onDelete) {
                Text(deleteLabel, color = MaterialTheme.colorScheme.error)
            }
        }
        Box(Modifier.weight(1f))
        TextButton(onClick = onDismiss) { Text("Отмена") }
        Button(onClick = onSave, enabled = canSave) { Text("Сохранить") }
    }
}

@Composable
fun HillHeader(tone: Tone, label: String, title: String, onEdit: () -> Unit) {
    val ink = Color(tone.ink)
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 132.dp)
            .clip(RoundedCornerShape(topStart = 22.dp, topEnd = 22.dp)),
    ) {
        Canvas(Modifier.matchParentSize()) {
            drawRect(
                brush = androidx.compose.ui.graphics.Brush.verticalGradient(
                    listOf(Color(tone.wash), Color(0xFFFFF5DB)),
                ),
            )
            drawCircle(
                color = Color(0xFFEDAA6F),
                radius = 22.dp.toPx(),
                center = Offset(size.width * 0.74f, size.height * 0.34f),
            )
            listOf(0.16f, 0.28f, 0.46f, 0.72f, 1f).forEachIndexed { index, alpha ->
                val crest = size.height * (0.48f + index * 0.09f)
                val path = Path().apply {
                    moveTo(0f, size.height)
                    quadraticTo(size.width * 0.28f, crest, size.width * 0.55f, crest + 10f)
                    quadraticTo(size.width * 0.82f, crest - 16f, size.width, crest * 0.72f)
                    lineTo(size.width, size.height)
                    close()
                }
                drawPath(path, ink.copy(alpha = alpha))
            }
        }
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .align(Alignment.BottomStart)
                .padding(start = 16.dp, end = 4.dp, bottom = 8.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(label, style = MaterialTheme.typography.labelLarge, color = ink, modifier = Modifier.weight(1f))
                IconButton(onClick = onEdit) {
                    Icon(Icons.Filled.Edit, contentDescription = "Переименовать", tint = ink)
                }
            }
            Text(
                title,
                style = MaterialTheme.typography.headlineSmall,
                color = Color(0xFF17312B),
                modifier = Modifier.padding(bottom = 8.dp, end = 12.dp),
            )
        }
    }
}

@Composable
fun ActivityBlock(
    board: Board,
    index: Int,
    showDirection: Boolean,
    onEdit: () -> Unit,
    onTodo: () -> Unit,
    onDone: () -> Unit,
) {
    val activity = board.activities.getOrNull(index) ?: return
    val direction = board.directions.getOrNull(activity.direction)
    Row(modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp), verticalAlignment = Alignment.Top) {
        Column(
            modifier = Modifier
                .weight(1f)
                .clickable(onClick = onEdit)
                .padding(vertical = 8.dp),
        ) {
            Text(activity.name, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            if (showDirection && direction != null) {
                Text(direction.name, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Text(activity.nextAction, style = MaterialTheme.typography.bodyLarge)
            if (activity.resume.isNotBlank()) {
                Text(
                    "Где остановился",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.primary,
                    modifier = Modifier.padding(top = 6.dp),
                )
                Text(activity.resume, style = MaterialTheme.typography.bodyMedium)
            }
        }
        IconButton(onClick = onTodo, modifier = Modifier.size(48.dp)) {
            Icon(Icons.Filled.Add, contentDescription = "В TODO")
        }
        IconButton(onClick = onDone, modifier = Modifier.size(48.dp)) {
            Icon(Icons.Filled.Check, contentDescription = "В DONE")
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun NodeFace(
    name: String,
    icon: String,
    tone: Tone,
    selected: Boolean,
    dimmed: Boolean,
    subtitle: String?,
    onClick: () -> Unit,
    onLongClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val dark = androidx.compose.foundation.isSystemInDarkTheme()
    Surface(
        modifier = modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp)
            .alpha(if (dimmed) 0.54f else 1f),
        shape = RoundedCornerShape(18.dp),
        color = tone.wash(dark),
        border = BorderStroke(if (selected) 2.dp else 1.dp, tone.ink(dark)),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .combinedClickable(
                    onClick = onClick,
                    onLongClick = onLongClick,
                    onLongClickLabel = "Изменить",
                )
                .padding(horizontal = 10.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Icon(
                iconFor(icon),
                contentDescription = null,
                tint = tone.ink(dark),
                modifier = Modifier.size(20.dp),
            )
            Column(Modifier.weight(1f)) {
                Text(
                    RuHyphen.mark(name),
                    style = MaterialTheme.typography.titleSmall.syllableWrap(),
                    color = tone.ink(dark),
                    maxLines = 4,
                    overflow = TextOverflow.Ellipsis,
                )
                if (!subtitle.isNullOrBlank()) {
                    Text(
                        RuHyphen.mark(subtitle),
                        style = MaterialTheme.typography.bodySmall.syllableWrap(),
                        color = tone.ink(dark).copy(alpha = 0.8f),
                        maxLines = 4,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
        }
    }
}

@Composable
fun EmptyLine(text: String) {
    Text(
        text,
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(vertical = 8.dp),
    )
}

@Composable
fun ColorSwatch(tone: Tone, selected: Boolean, onClick: () -> Unit) {
    val dark = androidx.compose.foundation.isSystemInDarkTheme()
    Surface(
        onClick = onClick,
        modifier = Modifier
            .size(48.dp)
            .semantics { contentDescription = "Цвет" },
        shape = CircleShape,
        color = tone.wash(dark),
        border = BorderStroke(if (selected) 3.dp else 1.dp, tone.ink(dark)),
    ) {}
}

@Composable
fun Dot(color: Color) {
    Box(
        Modifier
            .size(8.dp)
            .clip(CircleShape)
            .background(color),
    )
}
