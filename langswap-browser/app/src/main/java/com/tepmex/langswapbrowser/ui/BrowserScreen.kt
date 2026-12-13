package com.tepmex.langswapbrowser.ui

import android.annotation.SuppressLint
import android.graphics.Bitmap
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.wrapContentWidth
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.automirrored.filled.Article
import androidx.compose.material.icons.automirrored.filled.MenuBook
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Button
import androidx.compose.material3.Surface
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withLink
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.tepmex.langswapbrowser.nlp.Substitution
import kotlinx.coroutines.flow.distinctUntilChanged
import org.json.JSONObject

private const val READER_JS = """
(function() {
  function visible(el) {
    var s = window.getComputedStyle(el);
    return s && s.display !== 'none' && s.visibility !== 'hidden';
  }
  var root = document.querySelector('article') || document.querySelector('main') || document.body;
  var blocks = [];
  var nodes = root.querySelectorAll('h1,h2,h3,h4,p,li,blockquote,pre,figcaption');
  for (var i = 0; i < nodes.length; i++) {
    var n = nodes[i];
    if (!visible(n)) continue;
    var t = (n.innerText || '').replace(/\s+/g, ' ').trim();
    if (t.length >= 2) blocks.push(t);
  }
  if (blocks.length === 0) {
    var fallback = (root.innerText || '').trim();
    if (fallback) blocks.push(fallback);
  }
  return JSON.stringify({title: document.title || '', blocks: blocks});
})();
"""

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun BrowserScreen(viewModel: BrowserViewModel, modifier: Modifier = Modifier) {
    val state by viewModel.state.collectAsState()
    var webView by remember { mutableStateOf<WebView?>(null) }
    var pendingUrl by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(state.loadSerial) {
        val url = state.requestedUrl
        if (state.loadSerial > 0 && !url.isNullOrBlank()) {
            pendingUrl = url
            webView?.loadUrl(url)
        }
    }

    Scaffold(
        modifier = modifier,
        topBar = {
            if (!state.readerOpen) Column {
                TopAppBar(
                    title = { Text("LangSwap") },
                    actions = {
                        IconButton(onClick = { webView?.goBack() }, enabled = state.canGoBack) {
                            Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Назад")
                        }
                        IconButton(onClick = { webView?.goForward() }, enabled = state.canGoForward) {
                            Icon(Icons.AutoMirrored.Filled.ArrowForward, contentDescription = "Вперёд")
                        }
                        IconButton(onClick = { webView?.reload() }) {
                            Icon(Icons.Default.Refresh, contentDescription = "Обновить")
                        }
                        IconButton(onClick = {
                            val view = webView ?: return@IconButton
                            view.evaluateJavascript(READER_JS) { raw ->
                                val parsed = decodeJs(raw)
                                val title = parsed.optString("title")
                                val blocks = mutableListOf<String>()
                                val array = parsed.optJSONArray("blocks")
                                if (array != null) {
                                    for (i in 0 until array.length()) blocks += array.getString(i)
                                }
                                viewModel.showReader(title, blocks)
                            }
                        }) {
                            Icon(Icons.AutoMirrored.Filled.MenuBook, contentDescription = "Режим чтения")
                        }
                        IconButton(onClick = { viewModel.openSettings(true) }) {
                            Icon(Icons.Default.Settings, contentDescription = "Настройки")
                        }
                    },
                )
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 12.dp, vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    OutlinedTextField(
                        value = state.address,
                        onValueChange = viewModel::setAddress,
                        modifier = Modifier.weight(1f),
                        singleLine = true,
                        label = { Text("Адрес") },
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Go),
                        keyboardActions = KeyboardActions(onGo = {
                            val url = viewModel.normalizeAddress(state.address)
                            viewModel.setAddress(url)
                            webView?.loadUrl(url)
                        }),
                    )
                    Spacer(Modifier.width(8.dp))
                    Button(onClick = {
                        val url = viewModel.normalizeAddress(state.address)
                        viewModel.setAddress(url)
                        webView?.loadUrl(url)
                    }) { Text("Открыть") }
                }
                if (state.loading) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            }
        },
    ) { padding ->
        Box(Modifier.padding(padding).fillMaxSize()) {
            BrowserWebView(
                initialUrl = state.address,
                pendingUrl = pendingUrl,
                onCreated = { webView = it },
                onStarted = viewModel::onPageStarted,
                onFinished = viewModel::onPageFinished,
                onNav = viewModel::onNavigationState,
            )
            if (!state.modelReady && !state.settingsOpen && !state.readerOpen) {
                ModelPrompt(
                    state = state,
                    onDownload = viewModel::downloadModel,
                    modifier = Modifier.align(Alignment.TopCenter).padding(12.dp),
                )
            }
            if (state.readerOpen) {
                ReaderPane(state = state, viewModel = viewModel)
            }
            if (state.settingsOpen) {
                SettingsPane(
                    state = state,
                    viewModel = viewModel,
                    onOpenSample = {
                        viewModel.openSettings(false)
                        val html = webView?.context?.assets?.open("sample.html")?.bufferedReader()?.use { it.readText() }
                        if (html != null) {
                            webView?.loadDataWithBaseURL(
                                "https://langswap.local/sample.html",
                                html,
                                "text/html",
                                "utf-8",
                                null,
                            )
                        }
                    },
                )
            }
        }
    }

    val selected = state.selected
    if (selected != null) {
        WordSheet(selected) { viewModel.select(null) }
    }
}

@SuppressLint("SetJavaScriptEnabled")
@Composable
private fun BrowserWebView(
    initialUrl: String,
    pendingUrl: String?,
    onCreated: (WebView) -> Unit,
    onStarted: (String) -> Unit,
    onFinished: (String, String?, Boolean, Boolean) -> Unit,
    onNav: (Boolean, Boolean) -> Unit,
) {
    AndroidView(
        modifier = Modifier.fillMaxSize(),
        factory = { context ->
            WebView(context).apply {
                settings.javaScriptEnabled = true
                settings.domStorageEnabled = true
                settings.allowFileAccess = true
                webChromeClient = WebChromeClient()
                webViewClient = object : WebViewClient() {
                    override fun onPageStarted(view: WebView, url: String, favicon: Bitmap?) {
                        onStarted(url)
                    }

                    override fun onPageFinished(view: WebView, url: String) {
                        onFinished(url, view.title, view.canGoBack(), view.canGoForward())
                    }

                    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                        return false
                    }

                    override fun doUpdateVisitedHistory(view: WebView, url: String, isReload: Boolean) {
                        onNav(view.canGoBack(), view.canGoForward())
                    }
                }
                loadUrl(initialUrl.ifBlank { "https://ru.wikipedia.org/" })
                onCreated(this)
            }
        },
        update = { view ->
            onCreated(view)
            if (pendingUrl != null && view.url != pendingUrl) {
                view.loadUrl(pendingUrl)
            }
        },
    )
}

@Composable
private fun ReaderPane(state: BrowserState, viewModel: BrowserViewModel) {
    val listState = rememberLazyListState()
    LaunchedEffect(listState, state.sentences.size) {
        snapshotFlow { listState.layoutInfo.visibleItemsInfo.map { it.index }.toSet() }
            .distinctUntilChanged()
            .collect { indexes ->
                val ids = indexes.mapNotNull { state.sentences.getOrNull(it - 1)?.id }.toSet()
                viewModel.updateVisible(ids)
            }
    }
    Box(
        Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background),
    ) {
        Column(Modifier.fillMaxSize()) {
            if (state.sentences.isEmpty()) {
                Text(
                    "На странице не нашлось текста для чтения.",
                    Modifier.padding(start = 16.dp, end = 16.dp, top = 56.dp),
                )
            }
            LazyColumn(
                state = listState,
                modifier = Modifier.fillMaxSize().padding(horizontal = 16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                item { Spacer(Modifier.height(52.dp)) }
                items(state.sentences, key = { it.id }) { sentence ->
                    SentenceText(
                        sentence = sentence,
                        fontSp = state.fontSp,
                        onWord = viewModel::select,
                    )
                }
                item { Spacer(Modifier.height(32.dp)) }
            }
        }
        Row(
            Modifier
                .fillMaxWidth()
                .align(Alignment.TopCenter)
                .background(MaterialTheme.colorScheme.background)
                .padding(horizontal = 4.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = viewModel::closeReader) {
                Icon(Icons.AutoMirrored.Filled.Article, contentDescription = "К странице")
            }
            IconButton(onClick = { viewModel.openSettings(true) }) {
                Icon(Icons.Default.Settings, contentDescription = "Настройки")
            }
        }
    }
}

@Composable
private fun SentenceText(
    sentence: ReaderSentence,
    fontSp: Float,
    onWord: (Substitution) -> Unit,
) {
    val substitutions = sentence.substitutions.sortedBy { it.start }
    val annotated = buildAnnotatedString {
        var cursor = 0
        for (item in substitutions) {
            if (item.start < cursor || item.end > sentence.text.length || item.start >= item.end) continue
            append(sentence.text.substring(cursor, item.start))
            withLink(
                LinkAnnotation.Clickable(
                    tag = item.start.toString(),
                    styles = TextLinkStyles(
                        style = SpanStyle(
                            color = Color(0xFF1E5A48),
                            fontWeight = FontWeight.SemiBold,
                            textDecoration = TextDecoration.Underline,
                        ),
                    ),
                    linkInteractionListener = { onWord(item) },
                ),
            ) {
                append(item.expression)
            }
            cursor = item.end
        }
        if (cursor < sentence.text.length) append(sentence.text.substring(cursor))
    }
    Text(
        text = annotated,
        fontSize = fontSp.sp,
        lineHeight = (fontSp * 1.45f).sp,
        color = MaterialTheme.colorScheme.onBackground,
    )
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
private fun WordSheet(item: Substitution, onDismiss: () -> Unit) {
    ModalBottomSheet(onDismissRequest = onDismiss) {
        Column(
            Modifier
                .fillMaxWidth()
                .padding(horizontal = 24.dp)
                .padding(bottom = 28.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            RubyExpression(expression = item.expression, pinyin = item.pinyin)
            if (item.meaning.isNotBlank()) {
                Spacer(Modifier.height(10.dp))
                Text(
                    item.meaning,
                    style = MaterialTheme.typography.bodyLarge,
                    textAlign = TextAlign.Center,
                    color = MaterialTheme.colorScheme.onSurface,
                )
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun RubyExpression(expression: String, pinyin: String) {
    val pairs = PinyinRuby.align(expression, pinyin)
    val readingColor = MaterialTheme.colorScheme.onSurfaceVariant
    if (pairs != null) {
        FlowRow(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.Center,
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            pairs.forEach { pair ->
                Column(
                    modifier = Modifier.padding(horizontal = 3.dp).wrapContentWidth(),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text(
                        pair.reading,
                        fontSize = 13.sp,
                        lineHeight = 16.sp,
                        color = readingColor,
                        textAlign = TextAlign.Center,
                    )
                    Text(
                        pair.glyph,
                        fontSize = 32.sp,
                        lineHeight = 38.sp,
                        fontWeight = FontWeight.Medium,
                        textAlign = TextAlign.Center,
                    )
                }
            }
        }
    } else {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            if (pinyin.isNotBlank()) {
                Text(
                    pinyin,
                    fontSize = 13.sp,
                    lineHeight = 16.sp,
                    color = readingColor,
                    textAlign = TextAlign.Center,
                )
            }
            Text(
                expression,
                fontSize = 32.sp,
                lineHeight = 38.sp,
                fontWeight = FontWeight.Medium,
                textAlign = TextAlign.Center,
            )
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun SettingsPane(
    state: BrowserState,
    viewModel: BrowserViewModel,
    onOpenSample: () -> Unit,
) {
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) viewModel.importDatabase(uri)
    }
    Column(
        Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Настройки", style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
            TextButton(onClick = { viewModel.openSettings(false) }) { Text("Закрыть") }
        }
        Spacer(Modifier.height(8.dp))
        Text(state.modelStatus)
        if (!state.modelReady) {
            Spacer(Modifier.height(8.dp))
            ModelDownloadButton(state, viewModel::downloadModel)
        }
        Spacer(Modifier.height(8.dp))
        Text(state.status)
        state.lexicon?.let {
            Text("Модель базы: ${it.modelId}")
            Text("Ревизия: ${it.revision}")
            Text("Контекстов: ${it.contextCount}")
        }
        state.error?.let {
            Spacer(Modifier.height(8.dp))
            Text(it, color = MaterialTheme.colorScheme.error)
        }
        Spacer(Modifier.height(16.dp))
        Button(onClick = { picker.launch(arrayOf("*/*")) }) { Text("Загрузить SQLite") }
        Spacer(Modifier.height(8.dp))
        Button(onClick = viewModel::loadSampleDatabase) { Text("Открыть пример базы") }
        Spacer(Modifier.height(8.dp))
        Button(onClick = onOpenSample) { Text("Открыть пример статьи") }
        Spacer(Modifier.height(16.dp))
        Text("Ансамбль", style = MaterialTheme.typography.titleMedium)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            state.availableModes.forEach { mode ->
                FilterChip(
                    selected = state.mode == mode,
                    onClick = { viewModel.setMode(mode) },
                    label = { Text(mode) },
                )
            }
        }
        Spacer(Modifier.height(16.dp))
        Text("Размер текста: ${state.fontSp.toInt()}")
        Slider(
            value = state.fontSp,
            onValueChange = viewModel::setFont,
            valueRange = 16f..28f,
        )
        Spacer(Modifier.height(8.dp))
        Text("Записей в кеше: ${state.cacheEntries}")
        TextButton(onClick = viewModel::clearCache) { Text("Очистить кеш страниц") }
        Spacer(Modifier.height(16.dp))
        Text(
            "Подстановка выполняется на устройстве. Сомнительные совпадения остаются на русском.",
            style = MaterialTheme.typography.bodySmall,
        )
    }
}

@Composable
private fun ModelPrompt(
    state: BrowserState,
    onDownload: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        modifier = modifier.fillMaxWidth(),
        shape = MaterialTheme.shapes.medium,
        tonalElevation = 3.dp,
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Модель E5-small", style = MaterialTheme.typography.titleMedium)
            Text("Для подстановки слов нужна локальная модель LiteRT, около 116 МБ. Она скачивается отдельно и остаётся на устройстве.")
            ModelDownloadButton(state, onDownload)
        }
    }
}

@Composable
private fun ModelDownloadButton(state: BrowserState, onDownload: () -> Unit) {
    val progress = state.modelDownload
    if (progress != null) {
        LinearProgressIndicator(progress = { progress }, modifier = Modifier.fillMaxWidth())
        Text("Загрузка ${(progress * 100).toInt()}%")
    } else {
        Button(onClick = onDownload, enabled = !state.modelReady) { Text("Загрузить модель") }
    }
}

private fun decodeJs(raw: String?): JSONObject {
    if (raw.isNullOrBlank() || raw == "null") return JSONObject()
    val unquoted = try {
        org.json.JSONTokener(raw).nextValue()
    } catch (_: Exception) {
        raw
    }
    val text = unquoted as? String ?: raw
    return try {
        JSONObject(text)
    } catch (_: Exception) {
        JSONObject()
    }
}
