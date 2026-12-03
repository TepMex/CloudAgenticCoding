package com.tepmex.kpt.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.automirrored.filled.Article
import androidx.compose.material.icons.automirrored.filled.LibraryBooks
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.automirrored.outlined.LibraryBooks
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.tepmex.kpt.R
import com.tepmex.kpt.domain.CenterAction
import com.tepmex.kpt.domain.Tab

@Composable
fun KptBottomBar(
    tab: Tab,
    center: CenterAction,
    backEnabled: Boolean,
    forwardEnabled: Boolean,
    onChains: () -> Unit,
    onBack: () -> Unit,
    onCenter: () -> Unit,
    onForward: () -> Unit,
    onSettings: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        modifier = modifier.fillMaxWidth(),
        color = MaterialTheme.colorScheme.surfaceContainer,
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 84.dp)
                .padding(vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceEvenly,
        ) {
            SideButton(
                selected = tab == Tab.Chains,
                icon = if (tab == Tab.Chains) {
                    Icons.AutoMirrored.Filled.LibraryBooks
                } else {
                    Icons.AutoMirrored.Outlined.LibraryBooks
                },
                label = stringResource(R.string.tab_chains),
                onClick = onChains,
                modifier = Modifier.weight(1f),
            )
            ArrowButton(
                enabled = backEnabled,
                icon = Icons.AutoMirrored.Filled.ArrowBack,
                label = stringResource(R.string.back_step),
                onClick = onBack,
                modifier = Modifier.weight(1f),
            )
            CenterButton(
                center = center,
                onClick = onCenter,
                modifier = Modifier.weight(1.2f),
            )
            ArrowButton(
                enabled = forwardEnabled,
                icon = Icons.AutoMirrored.Filled.ArrowForward,
                label = stringResource(R.string.forward_step),
                onClick = onForward,
                modifier = Modifier.weight(1f),
            )
            SideButton(
                selected = tab == Tab.Settings,
                icon = if (tab == Tab.Settings) Icons.Filled.Settings else Icons.Outlined.Settings,
                label = stringResource(R.string.tab_settings),
                onClick = onSettings,
                modifier = Modifier.weight(1f),
            )
        }
    }
}

@Composable
private fun SideButton(
    selected: Boolean,
    icon: ImageVector,
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    RoundButton(
        icon = icon,
        label = label,
        onClick = onClick,
        enabled = true,
        diameter = 56.dp,
        iconSize = 26.dp,
        container = if (selected) MaterialTheme.colorScheme.secondaryContainer else Color.Transparent,
        content = if (selected) {
            MaterialTheme.colorScheme.onSecondaryContainer
        } else {
            MaterialTheme.colorScheme.onSurfaceVariant
        },
        modifier = modifier.semantics {
            role = Role.Tab
            this.selected = selected
        },
    )
}

@Composable
private fun ArrowButton(
    enabled: Boolean,
    icon: ImageVector,
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    RoundButton(
        icon = icon,
        label = label,
        onClick = onClick,
        enabled = enabled,
        diameter = 56.dp,
        iconSize = 26.dp,
        container = if (enabled) MaterialTheme.colorScheme.secondaryContainer else Color.Transparent,
        content = if (enabled) {
            MaterialTheme.colorScheme.onSecondaryContainer
        } else {
            MaterialTheme.colorScheme.onSurfaceVariant
        },
        modifier = modifier.semantics { role = Role.Button },
    )
}

@Composable
private fun CenterButton(
    center: CenterAction,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val enabled = center != CenterAction.SaveDisabled && center != CenterAction.FinishDisabled
    val icon: ImageVector
    val label: String
    val container: Color
    val content: Color
    when (center) {
        CenterAction.Save -> {
            icon = Icons.AutoMirrored.Filled.Send
            label = stringResource(R.string.save_step)
            container = MaterialTheme.colorScheme.primary
            content = MaterialTheme.colorScheme.onPrimary
        }
        CenterAction.SaveDisabled -> {
            icon = Icons.AutoMirrored.Filled.Send
            label = stringResource(R.string.save_disabled)
            container = MaterialTheme.colorScheme.surfaceVariant
            content = MaterialTheme.colorScheme.onSurfaceVariant
        }
        CenterAction.Finish -> {
            icon = Icons.Filled.Check
            label = stringResource(R.string.finish_chain)
            container = MaterialTheme.colorScheme.primary
            content = MaterialTheme.colorScheme.onPrimary
        }
        CenterAction.FinishDisabled -> {
            icon = Icons.Filled.Check
            label = stringResource(R.string.finish_disabled)
            container = MaterialTheme.colorScheme.surfaceVariant
            content = MaterialTheme.colorScheme.onSurfaceVariant
        }
        CenterAction.OpenCapture -> {
            icon = Icons.AutoMirrored.Filled.Article
            label = stringResource(R.string.open_capture)
            container = MaterialTheme.colorScheme.primaryContainer
            content = MaterialTheme.colorScheme.onPrimaryContainer
        }
    }
    RoundButton(
        icon = icon,
        label = label,
        onClick = onClick,
        enabled = enabled,
        diameter = 72.dp,
        iconSize = 34.dp,
        container = container,
        content = content,
        modifier = modifier.semantics { role = Role.Button },
    )
}

@Composable
private fun RoundButton(
    icon: ImageVector,
    label: String,
    onClick: () -> Unit,
    enabled: Boolean,
    diameter: Dp,
    iconSize: Dp,
    container: Color,
    content: Color,
    modifier: Modifier = Modifier,
) {
    Box(modifier = modifier, contentAlignment = Alignment.Center) {
        Surface(
            onClick = onClick,
            enabled = enabled,
            modifier = Modifier.size(diameter),
            shape = CircleShape,
            color = container,
            contentColor = content,
        ) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Icon(
                    imageVector = icon,
                    contentDescription = label,
                    modifier = Modifier.size(iconSize),
                )
            }
        }
    }
}
