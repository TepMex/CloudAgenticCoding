package com.tepmex.kpt.ui

import android.content.ClipData
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.ClipEntry
import androidx.compose.ui.platform.LocalClipboard
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.tepmex.kpt.R
import com.tepmex.kpt.domain.Chain
import com.tepmex.kpt.domain.Step
import com.tepmex.kpt.domain.formatChain
import com.tepmex.kpt.domain.isPristine
import kotlinx.coroutines.launch

@Composable
fun ChainsScreen(
    viewModel: KptViewModel,
    modifier: Modifier = Modifier,
) {
    val chains by viewModel.chains.collectAsStateWithLifecycle()
    val ready by viewModel.chainsReady.collectAsStateWithLifecycle()
    val draft by viewModel.draft.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val copy = rememberCopy()
    var pendingDelete by remember { mutableStateOf<Chain?>(null) }
    val deleting = pendingDelete

    if (deleting != null) {
        AlertDialog(
            onDismissRequest = { pendingDelete = null },
            title = { Text(stringResource(R.string.delete_chain_title)) },
            text = {
                Text(
                    stringResource(
                        R.string.delete_chain_body,
                        formatStamp(context, deleting.createdAtMillis),
                    ),
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    viewModel.delete(deleting.id)
                    pendingDelete = null
                }) { Text(stringResource(R.string.delete)) }
            },
            dismissButton = {
                TextButton(onClick = { pendingDelete = null }) { Text(stringResource(R.string.dismiss)) }
            },
        )
    }

    Column(modifier = modifier.fillMaxSize()) {
        Text(
            text = stringResource(R.string.tab_chains),
            style = MaterialTheme.typography.headlineMedium,
            modifier = Modifier
                .padding(horizontal = 16.dp, vertical = 12.dp)
                .semantics { heading() },
        )
        if (!draft.isPristine()) {
            Text(
                text = stringResource(R.string.draft_at, Step.entries[draft.index].name),
                style = MaterialTheme.typography.bodyLarge,
                color = MaterialTheme.colorScheme.primary,
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp),
            )
        }
        when {
            !ready -> Unit
            chains.isEmpty() -> {
                Text(
                    text = stringResource(R.string.chains_empty),
                    style = MaterialTheme.typography.bodyLarge,
                    modifier = Modifier.padding(horizontal = 16.dp),
                )
            }
            else -> {
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .verticalScroll(rememberScrollState())
                        .padding(start = 16.dp, end = 16.dp, bottom = 16.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    chains.forEach { chain ->
                        ChainCard(
                            chain = chain,
                            onCopy = {
                                copy(formatChain(chain.slots, formatStamp(context, chain.createdAtMillis)))
                                viewModel.copied()
                            },
                            onDelete = { pendingDelete = chain },
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun ChainCard(
    chain: Chain,
    onCopy: () -> Unit,
    onDelete: () -> Unit,
) {
    val context = LocalContext.current
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(
                text = formatStamp(context, chain.createdAtMillis),
                style = MaterialTheme.typography.titleMedium,
            )
            Step.entries.forEachIndexed { index, step ->
                if (index > 0) {
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                }
                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(
                        text = "${step.name} — ${step.english}",
                        style = MaterialTheme.typography.titleMedium,
                    )
                    Text(
                        text = step.russian,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Text(
                        text = chain.slots.getOrElse(index) { "" },
                        style = MaterialTheme.typography.bodyLarge,
                        modifier = Modifier.padding(top = 4.dp),
                    )
                }
            }
            Button(
                onClick = onCopy,
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 48.dp),
            ) {
                Text(stringResource(R.string.copy), style = MaterialTheme.typography.titleMedium)
            }
            OutlinedButton(
                onClick = onDelete,
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 48.dp),
            ) {
                Text(stringResource(R.string.delete), style = MaterialTheme.typography.titleMedium)
            }
        }
    }
}

@Composable
private fun rememberCopy(): (String) -> Unit {
    val clipboard = LocalClipboard.current
    val scope = rememberCoroutineScope()
    return { text ->
        scope.launch {
            clipboard.setClipEntry(ClipEntry(ClipData.newPlainText("kpt", text)))
        }
    }
}
