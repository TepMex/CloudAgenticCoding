package com.tepmex.langswapbrowser

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Modifier
import com.tepmex.langswapbrowser.ui.BrowserScreen
import com.tepmex.langswapbrowser.ui.BrowserViewModel
import com.tepmex.langswapbrowser.ui.theme.LangSwapTheme

class MainActivity : ComponentActivity() {
    private val viewModel: BrowserViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        handleIntent(intent)
        setContent {
            LangSwapTheme {
                BrowserScreen(viewModel = viewModel, modifier = Modifier.fillMaxSize())
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIntent(intent)
    }

    private fun handleIntent(intent: Intent?) {
        if (intent == null) return
        val shared = intent.getStringExtra(Intent.EXTRA_TEXT)
        val data = intent.dataString
        val incoming = shared ?: data
        if (!incoming.isNullOrBlank()) {
            viewModel.openIncoming(incoming)
        }
    }
}
