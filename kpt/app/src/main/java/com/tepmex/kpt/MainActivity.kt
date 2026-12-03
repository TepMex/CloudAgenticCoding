package com.tepmex.kpt

import android.os.Bundle
import android.view.View
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Modifier
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import com.tepmex.kpt.ui.KptAppShell
import com.tepmex.kpt.ui.KptViewModelFactory
import com.tepmex.kpt.ui.theme.KptTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        installSplashScreen()
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        window.decorView.importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
        val app = application as KptApp
        setContent {
            KptTheme {
                KptAppShell(
                    factory = KptViewModelFactory(app),
                    modifier = Modifier.fillMaxSize(),
                )
            }
        }
    }
}
