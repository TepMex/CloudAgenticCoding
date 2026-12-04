package com.tepmex.mifitglobalstat

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Modifier
import com.tepmex.mifitglobalstat.ui.GlobalStatAppShell
import com.tepmex.mifitglobalstat.ui.GlobalStatViewModelFactory
import com.tepmex.mifitglobalstat.ui.theme.GlobalStatTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val app = application as GlobalStatApp
        val factory = GlobalStatViewModelFactory(app.repository)
        setContent {
            GlobalStatTheme {
                GlobalStatAppShell(
                    factory = factory,
                    modifier = Modifier.fillMaxSize(),
                )
            }
        }
    }
}
