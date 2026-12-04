package com.tepmex.mifitglobalstat.ui.stats

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Sync
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.zIndex
import com.tepmex.mifitglobalstat.domain.MonthlyStats
import com.tepmex.mifitglobalstat.domain.StatMetric
import com.tepmex.mifitglobalstat.domain.YearBand
import com.tepmex.mifitglobalstat.ui.StatsUiState

private val MonthLabels = listOf(
    "янв", "фев", "мар", "апр", "май", "июн",
    "июл", "авг", "сен", "окт", "ноя", "дек",
)

private val YearCol = 52.dp
private val MonthCol = 58.dp
private val Up = Color(0xFF1F7A4D)
private val Down = Color(0xFFB23A48)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun StatsScreen(
    state: StatsUiState,
    onMetric: (StatMetric) -> Unit,
    onSync: () -> Unit,
    onExport: () -> Unit,
    onSignOut: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val paper = MaterialTheme.colorScheme.background
    Scaffold(
        modifier = modifier,
        containerColor = paper,
        topBar = {
            TopAppBar(
                title = { Text("mifit-globalstat") },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = paper,
                    titleContentColor = MaterialTheme.colorScheme.primary,
                ),
                actions = {
                    if (state.hasSamples) {
                        TextButton(onClick = onExport) { Text("CSV") }
                    }
                    if (state.syncing) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(22.dp),
                            strokeWidth = 2.dp,
                        )
                    } else {
                        IconButton(onClick = onSync) {
                            Icon(Icons.Filled.Sync, contentDescription = "Синхронизация")
                        }
                    }
                    TextButton(onClick = onSignOut) { Text("Выход") }
                },
            )
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(horizontal = 12.dp),
        ) {
            MetricPicker(selected = state.metric, onMetric = onMetric)
            Text(
                text = metricHint(state.metric),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Text(
                text = "Под строкой — изменение к тому же месяцу прошлого года.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            state.progress?.let {
                Text(
                    text = "Синхронизация $it",
                    style = MaterialTheme.typography.labelLarge,
                    modifier = Modifier.padding(top = 6.dp),
                )
            }
            state.statusMessage?.let {
                Text(
                    text = it,
                    style = MaterialTheme.typography.labelLarge,
                    modifier = Modifier.padding(top = 6.dp),
                )
            }
            state.error?.let {
                Text(
                    text = it,
                    color = MaterialTheme.colorScheme.error,
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.padding(top = 6.dp),
                )
            }
            Spacer(Modifier.height(8.dp))
            if (state.bands.isEmpty()) {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Text(
                        text = if (state.syncing) {
                            "Загрузка истории. Первая синхронизация идёт по месяцам и может занять несколько минут."
                        } else {
                            "Нет данных. Нажмите синхронизацию, чтобы загрузить шаги, калории и сон."
                        },
                        style = MaterialTheme.typography.bodyLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            } else {
                YearGrid(
                    bands = state.bands,
                    metric = state.metric,
                    paper = paper,
                    modifier = Modifier.fillMaxSize(),
                )
            }
        }
    }
}

@Composable
private fun MetricPicker(
    selected: StatMetric,
    onMetric: (StatMetric) -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .horizontalScroll(rememberScrollState())
            .padding(bottom = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        StatMetric.entries.forEach { metric ->
            FilterChip(
                selected = metric == selected,
                onClick = { onMetric(metric) },
                label = { Text(metricLabel(metric)) },
            )
        }
    }
}

@Composable
private fun YearGrid(
    bands: List<YearBand>,
    metric: StatMetric,
    paper: Color,
    modifier: Modifier = Modifier,
) {
    val horizontal = rememberScrollState()
    val vertical = rememberScrollState()
    val scrollX = horizontal.value.toFloat()
    val scrollY = vertical.value.toFloat()
    Column(
        modifier = modifier
            .verticalScroll(vertical)
            .horizontalScroll(horizontal)
            .padding(bottom = 24.dp),
    ) {
        Row(
            modifier = Modifier
                .zIndex(2f)
                .graphicsLayer { translationY = scrollY }
                .background(paper)
                .height(28.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            PinnedCell(widthFraction = scrollX, paper = paper) {}
            MonthLabels.forEach { label ->
                Cell(label, MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        bands.forEach { band ->
            Row(
                modifier = Modifier.height(32.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                PinnedCell(widthFraction = scrollX, paper = paper) {
                    Text(
                        text = band.year.toString(),
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.primary,
                    )
                }
                band.months.forEach { cell ->
                    Cell(MonthlyStats.formatValue(metric, cell.value))
                }
            }
            Row(
                modifier = Modifier
                    .height(24.dp)
                    .padding(bottom = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                PinnedCell(widthFraction = scrollX, paper = paper) {}
                band.months.forEach { cell ->
                    Cell(
                        text = MonthlyStats.formatPercent(cell.yoyPercent),
                        color = percentColor(cell.yoyPercent),
                        sizeSp = 11,
                    )
                }
            }
        }
    }
}

@Composable
private fun PinnedCell(
    widthFraction: Float,
    paper: Color,
    content: @Composable () -> Unit,
) {
    Box(
        modifier = Modifier
            .zIndex(1f)
            .graphicsLayer { translationX = widthFraction }
            .width(YearCol)
            .background(paper),
        contentAlignment = Alignment.CenterStart,
    ) {
        content()
    }
}

@Composable
private fun Cell(
    text: String,
    color: Color = MaterialTheme.colorScheme.onSurface,
    sizeSp: Int = 13,
) {
    Text(
        text = text,
        modifier = Modifier.width(MonthCol),
        textAlign = TextAlign.Center,
        fontFamily = FontFamily.Monospace,
        fontSize = sizeSp.sp,
        color = color,
        maxLines = 1,
    )
}

@Composable
private fun percentColor(percent: Int?): Color = when {
    percent == null || percent == 0 -> MaterialTheme.colorScheme.onSurfaceVariant
    percent > 0 -> Up
    else -> Down
}

private fun metricLabel(metric: StatMetric): String = when (metric) {
    StatMetric.Steps -> "Шаги"
    StatMetric.Calories -> "Ккал"
    StatMetric.SleepDuration -> "Сон"
    StatMetric.SleepScore -> "Оценка"
}

private fun metricHint(metric: StatMetric): String = when (metric) {
    StatMetric.Steps -> "Сумма шагов за месяц."
    StatMetric.Calories -> "Сумма калорий за месяц."
    StatMetric.SleepDuration -> "Средняя длительность сна, часы."
    StatMetric.SleepScore -> "Средняя оценка сна."
}
