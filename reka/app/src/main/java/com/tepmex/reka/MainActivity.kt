package com.tepmex.reka

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Modifier
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import com.tepmex.reka.ui.RekaAppShell
import com.tepmex.reka.ui.RekaViewModelFactory
import com.tepmex.reka.ui.theme.RekaTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        installSplashScreen()
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val app = application as RekaApp
        setContent {
            RekaTheme {
                RekaAppShell(
                    factory = RekaViewModelFactory(app),
                    modifier = Modifier.fillMaxSize(),
                )
            }
        }
    }
}
