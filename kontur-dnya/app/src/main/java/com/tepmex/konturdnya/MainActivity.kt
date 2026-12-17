package com.tepmex.konturdnya

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Modifier
import com.tepmex.konturdnya.ui.JournalViewModelFactory
import com.tepmex.konturdnya.ui.KonturAppShell
import com.tepmex.konturdnya.ui.theme.KonturTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val app = application as KonturDnyaApp
        val factory = JournalViewModelFactory(app.repository)
        setContent {
            KonturTheme {
                KonturAppShell(
                    factory = factory,
                    modifier = Modifier.fillMaxSize(),
                )
            }
        }
    }
}
