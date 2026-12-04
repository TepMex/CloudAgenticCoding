package com.tepmex.inbox.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.tepmex.inbox.R
import com.tepmex.inbox.domain.InboxStats
import com.tepmex.inbox.domain.StatsBucket
import com.tepmex.inbox.domain.StatsGrain
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

@Composable
fun StatisticsScreen(
    viewModel: InboxViewModel,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val createdAt by viewModel.createdAtMillis.collectAsStateWithLifecycle()
    var grainName by rememberSaveable { mutableStateOf(StatsGrain.Day.name) }
    val grain = StatsGrain.valueOf(grainName)
    val context = LocalContext.current
    val export = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/csv")) { uri ->
        if (uri != null) viewModel.writeStatistics(context.contentResolver, uri)
    }
    val zone = ZoneId.systemDefault()
    val today = LocalDate.now(zone)
    val series = createdAt?.let { stamps ->
        InboxStats.screen(stamps, grain, today, zone).asReversed()
    }
    val period = when (grain) {
        StatsGrain.Day -> stringResource(R.string.stats_period_days)
        StatsGrain.Week -> stringResource(R.string.stats_period_weeks)
        StatsGrain.Month -> stringResource(R.string.stats_period_months)
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState()),
    ) {
        TextButton(
            onClick = onBack,
            modifier = Modifier
                .padding(horizontal = 4.dp)
                .heightIn(min = 48.dp),
        ) {
            Text(stringResource(R.string.back), style = MaterialTheme.typography.titleMedium)
        }
        Text(
            text = stringResource(R.string.stats_title),
            style = MaterialTheme.typography.headlineMedium,
            modifier = Modifier
                .padding(horizontal = 16.dp)
                .semantics { heading() },
        )
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 12.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            GrainButton(
                label = stringResource(R.string.stats_days),
                selected = grain == StatsGrain.Day,
                onClick = { grainName = StatsGrain.Day.name },
                modifier = Modifier.weight(1f),
            )
            GrainButton(
                label = stringResource(R.string.stats_weeks),
                selected = grain == StatsGrain.Week,
                onClick = { grainName = StatsGrain.Week.name },
                modifier = Modifier.weight(1f),
            )
            GrainButton(
                label = stringResource(R.string.stats_months),
                selected = grain == StatsGrain.Month,
                onClick = { grainName = StatsGrain.Month.name },
                modifier = Modifier.weight(1f),
            )
        }
        Text(
            text = period,
            style = MaterialTheme.typography.titleLarge,
            modifier = Modifier.padding(horizontal = 16.dp),
        )
        if (series != null) {
            Text(
                text = stringResource(R.string.stats_total, series.sumOf { it.count }),
                style = MaterialTheme.typography.bodyLarge,
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp),
            )
        }
        Button(
            onClick = { export.launch("inbox-статистика.csv") },
            enabled = createdAt != null,
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 8.dp)
                .heightIn(min = 48.dp),
        ) {
            Text(stringResource(R.string.stats_export), style = MaterialTheme.typography.titleMedium)
        }
        Text(
            text = stringResource(R.string.stats_export_hint),
            style = MaterialTheme.typography.bodyLarge,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(horizontal = 16.dp),
        )
        if (series != null) {
            val peak = series.maxOfOrNull { it.count } ?: 0
            Column(
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                series.forEach { bucket ->
                    BucketRow(grain = grain, bucket = bucket, peak = peak)
                }
            }
        }
    }
}

@Composable
private fun GrainButton(
    label: String,
    selected: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val text = @Composable {
        Text(
            text = label,
            style = MaterialTheme.typography.titleMedium,
            textAlign = TextAlign.Center,
        )
    }
    val buttonModifier = modifier
        .heightIn(min = 48.dp)
        .semantics {
            role = Role.Tab
            this.selected = selected
        }
    if (selected) {
        Button(onClick = onClick, modifier = buttonModifier) { text() }
    } else {
        OutlinedButton(onClick = onClick, modifier = buttonModifier) { text() }
    }
}

@Composable
private fun BucketRow(grain: StatsGrain, bucket: StatsBucket, peak: Int) {
    val fraction = if (peak == 0) 0f else bucket.count.toFloat() / peak.toFloat()
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(
                text = bucketLabel(grain, bucket),
                style = MaterialTheme.typography.bodyLarge,
                modifier = Modifier.weight(1f),
            )
            Text(
                text = bucket.count.toString(),
                style = MaterialTheme.typography.titleMedium,
            )
        }
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(8.dp)
                .clip(RoundedCornerShape(4.dp))
                .background(MaterialTheme.colorScheme.surfaceVariant),
        ) {
            if (fraction > 0f) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth(fraction.coerceIn(0f, 1f))
                        .fillMaxHeight()
                        .background(MaterialTheme.colorScheme.primary),
                )
            }
        }
    }
}

private val dayLabel: DateTimeFormatter =
    DateTimeFormatter.ofPattern("d MMM", Locale.forLanguageTag("ru"))

private val monthLabel: DateTimeFormatter =
    DateTimeFormatter.ofPattern("LLLL yyyy", Locale.forLanguageTag("ru"))

private fun bucketLabel(grain: StatsGrain, bucket: StatsBucket): String = when (grain) {
    StatsGrain.Day -> bucket.start.format(dayLabel)
    StatsGrain.Week -> "${bucket.start.format(dayLabel)} – ${bucket.end.format(dayLabel)}"
    StatsGrain.Month -> bucket.start.format(monthLabel)
}
