package com.tepmex.reka.ui.theme

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.unit.dp

@Composable
fun RiverMark(modifier: Modifier = Modifier) {
    Canvas(modifier.size(36.dp)) {
        drawRoundRect(
            color = Color(0xFF176650),
            size = Size(size.width, size.height),
            cornerRadius = CornerRadius(12.dp.toPx(), 12.dp.toPx()),
        )
        val stroke = 2.2.dp.toPx()
        val color = Color(0xFFE6F8CD)
        listOf(0.38f, 0.55f, 0.72f).forEach { y ->
            drawLine(
                color = color,
                start = Offset(size.width * 0.18f, size.height * y),
                end = Offset(size.width * 0.42f, size.height * (y - 0.12f)),
                strokeWidth = stroke,
                cap = StrokeCap.Round,
            )
            drawLine(
                color = color,
                start = Offset(size.width * 0.42f, size.height * (y - 0.12f)),
                end = Offset(size.width * 0.82f, size.height * (y - 0.08f)),
                strokeWidth = stroke,
                cap = StrokeCap.Round,
            )
        }
    }
}
