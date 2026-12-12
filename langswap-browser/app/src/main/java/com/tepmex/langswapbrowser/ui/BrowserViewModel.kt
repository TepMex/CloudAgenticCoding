package com.tepmex.langswapbrowser.ui

import android.app.Application
import android.content.Context
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.tepmex.langswapbrowser.data.LemmaDictionary
import com.tepmex.langswapbrowser.data.LexiconDatabase
import com.tepmex.langswapbrowser.data.LexiconInfo
import com.tepmex.langswapbrowser.nlp.E5Embedder
import com.tepmex.langswapbrowser.nlp.ModelDownloader
import com.tepmex.langswapbrowser.nlp.ModelStore
import com.tepmex.langswapbrowser.nlp.PageCache
import com.tepmex.langswapbrowser.nlp.Substitution
import com.tepmex.langswapbrowser.nlp.SubstitutionEngine
import com.tepmex.langswapbrowser.nlp.TextPrep
import com.tepmex.langswapbrowser.nlp.XlmTokenizer
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File

data class ReaderSentence(
    val id: Int,
    val text: String,
    val substitutions: List<Substitution> = emptyList(),
    val processed: Boolean = false,
)

data class BrowserState(
    val address: String = "https://ru.wikipedia.org/",
    val pageUrl: String = "",
    val pageTitle: String = "",
    val loading: Boolean = false,
    val readerOpen: Boolean = false,
    val settingsOpen: Boolean = false,
    val status: String = "Загрузите базу SQLite в настройках",
    val modelStatus: String = "Модель ещё не загружена",
    val modelReady: Boolean = false,
    val modelDownload: Float? = null,
    val lexicon: LexiconInfo? = null,
    val mode: String = "strict_3",
    val availableModes: List<String> = listOf("strict_3", "balanced_4", "single_plain"),
    val sentences: List<ReaderSentence> = emptyList(),
    val processing: Boolean = false,
    val processedCount: Int = 0,
    val cacheEntries: Int = 0,
    val selected: Substitution? = null,
    val error: String? = null,
    val fontSp: Float = 20f,
    val canGoBack: Boolean = false,
    val canGoForward: Boolean = false,
    val loadSerial: Int = 0,
    val requestedUrl: String? = null,
)

class BrowserViewModel(application: Application) : AndroidViewModel(application) {
    private val prefs = application.getSharedPreferences("langswap", Context.MODE_PRIVATE)
    private val _state = MutableStateFlow(
        BrowserState(
            address = prefs.getString("last_url", "https://ru.wikipedia.org/") ?: "https://ru.wikipedia.org/",
            mode = prefs.getString("mode", "strict_3") ?: "strict_3",
            fontSp = prefs.getFloat("font_sp", 20f),
        ),
    )
    val state: StateFlow<BrowserState> = _state

    private var lexicon: LexiconDatabase? = null
    private var lemmas: LemmaDictionary? = null
    private var tokenizer: XlmTokenizer? = null
    private var embedder: E5Embedder? = null
    private val cache = PageCache(File(application.cacheDir, "pages"))
    private val engineLock = Mutex()
    private var engine: SubstitutionEngine? = null
    private var processJob: Job? = null
    private var downloadJob: Job? = null
    private val pending = LinkedHashMap<Int, Int>()
    private var visibleIds: Set<Int> = emptySet()
    private var generation = 0

    init {
        viewModelScope.launch(Dispatchers.IO) {
            prepareRuntime()
            restoreDatabase()
        }
    }

    fun setAddress(value: String) {
        _state.update { it.copy(address = value) }
    }

    fun normalizeAddress(raw: String): String {
        val trimmed = raw.trim()
        if (trimmed.isEmpty()) return trimmed
        if (trimmed.startsWith("http://") || trimmed.startsWith("https://") || trimmed.startsWith("file:")) {
            return trimmed
        }
        return "https://$trimmed"
    }

    fun openIncoming(raw: String) {
        val url = extractUrl(raw) ?: return
        _state.update {
            it.copy(
                address = url,
                settingsOpen = false,
                readerOpen = false,
                requestedUrl = url,
                loadSerial = it.loadSerial + 1,
            )
        }
    }

    fun onPageStarted(url: String) {
        _state.update { it.copy(loading = true, pageUrl = url, address = url, error = null) }
    }

    fun onPageFinished(url: String, title: String?, canBack: Boolean, canForward: Boolean) {
        prefs.edit().putString("last_url", url).apply()
        _state.update {
            it.copy(
                loading = false,
                pageUrl = url,
                pageTitle = title.orEmpty(),
                canGoBack = canBack,
                canGoForward = canForward,
            )
        }
    }

    fun onNavigationState(canBack: Boolean, canForward: Boolean) {
        _state.update { it.copy(canGoBack = canBack, canGoForward = canForward) }
    }

    fun openSettings(open: Boolean) {
        _state.update { it.copy(settingsOpen = open, cacheEntries = cache.size()) }
    }

    fun closeReader() {
        processJob?.cancel()
        _state.update { it.copy(readerOpen = false, selected = null) }
    }

    fun select(substitution: Substitution?) {
        _state.update { it.copy(selected = substitution) }
    }

    fun setMode(mode: String) {
        prefs.edit().putString("mode", mode).apply()
        _state.update { it.copy(mode = mode) }
        rebuildEngine()
        if (_state.value.readerOpen) restartProcessing()
    }

    fun setFont(size: Float) {
        prefs.edit().putFloat("font_sp", size).apply()
        _state.update { it.copy(fontSp = size) }
    }

    fun downloadModel() {
        if (downloadJob?.isActive == true || _state.value.modelReady) return
        downloadJob = viewModelScope.launch(Dispatchers.IO) {
            try {
                _state.update {
                    it.copy(modelDownload = 0f, error = null, modelStatus = "Загрузка модели E5-small")
                }
                val context = getApplication<Application>()
                val model = ModelDownloader.download(context) { fraction ->
                    _state.update { it.copy(modelDownload = fraction) }
                }
                if (tokenizer == null) {
                    tokenizer = XlmTokenizer.load(ModelStore.tokenizerFile(context))
                }
                embedder?.close()
                embedder = E5Embedder(model, tokenizer!!)
                _state.update {
                    it.copy(
                        modelReady = true,
                        modelDownload = null,
                        modelStatus = "LiteRT E5-small INT8 Dynamic, 128 токенов",
                        error = null,
                    )
                }
                rebuildEngine()
                if (_state.value.readerOpen) restartProcessing()
            } catch (error: Exception) {
                _state.update {
                    it.copy(
                        modelDownload = null,
                        modelReady = false,
                        modelStatus = "Модель не загружена",
                        error = error.message ?: "Не удалось скачать модель",
                    )
                }
            }
        }
    }

    fun clearCache() {
        cache.clear()
        _state.update { it.copy(cacheEntries = 0, status = "Кеш страниц очищен") }
    }

    fun importDatabase(uri: Uri) {
        viewModelScope.launch(Dispatchers.IO) {
            try {
                val target = File(getApplication<Application>().filesDir, "lexicon.sqlite")
                getApplication<Application>().contentResolver.openInputStream(uri)?.use { input ->
                    target.outputStream().use { output -> input.copyTo(output) }
                } ?: throw IllegalArgumentException("Не удалось прочитать файл")
                openDatabase(target)
            } catch (error: Exception) {
                _state.update { it.copy(error = error.message ?: "Не удалось загрузить базу") }
            }
        }
    }

    fun loadSampleDatabase() {
        viewModelScope.launch(Dispatchers.IO) {
            try {
                val target = File(getApplication<Application>().filesDir, "lexicon.sqlite")
                getApplication<Application>().assets.open("anki_reader_v2.sqlite").use { input ->
                    target.outputStream().use { output -> input.copyTo(output) }
                }
                openDatabase(target)
            } catch (error: Exception) {
                _state.update { it.copy(error = error.message ?: "Не удалось открыть пример базы") }
            }
        }
    }

    fun showReader(title: String, blocks: List<String>) {
        val sentences = mutableListOf<ReaderSentence>()
        var id = 0
        for (block in blocks) {
            for (sentence in TextPrep.splitSentences(block)) {
                sentences += ReaderSentence(id = id, text = sentence)
                id++
            }
        }
        generation++
        _state.update {
            it.copy(
                readerOpen = true,
                pageTitle = title.ifBlank { it.pageTitle },
                sentences = sentences,
                processedCount = 0,
                processing = sentences.isNotEmpty(),
                selected = null,
                status = if (lexicon == null) "Сначала загрузите базу SQLite" else "Обработка видимой части страницы",
            )
        }
        restartProcessing()
    }

    fun updateVisible(ids: Set<Int>) {
        visibleIds = ids
        synchronized(pending) {
            for (id in ids) {
                val sentence = _state.value.sentences.firstOrNull { it.id == id } ?: continue
                if (!sentence.processed) pending[id] = 0
            }
        }
    }

    private fun restartProcessing() {
        processJob?.cancel()
        val current = generation
        synchronized(pending) {
            pending.clear()
            _state.value.sentences.forEach { pending[it.id] = 1 }
        }
        processJob = viewModelScope.launch(Dispatchers.Default) {
            val activeEngine = synchronized(this@BrowserViewModel) { engine }
            if (activeEngine == null) {
                _state.update { it.copy(processing = false, status = missingReason()) }
                return@launch
            }
            while (current == generation) {
                val nextId = nextSentenceId() ?: break
                val sentence = _state.value.sentences.firstOrNull { it.id == nextId } ?: continue
                if (sentence.processed) continue
                val substitutions = try {
                    engineLock.withLock { activeEngine.processSentence(sentence.text) }
                } catch (error: Exception) {
                    _state.update { it.copy(error = error.message ?: "Ошибка обработки") }
                    emptyList()
                }
                if (current != generation) break
                _state.update { state ->
                    val updated = state.sentences.map {
                        if (it.id == nextId) it.copy(substitutions = substitutions, processed = true) else it
                    }
                    state.copy(
                        sentences = updated,
                        processedCount = updated.count { it.processed },
                        processing = updated.any { !it.processed },
                        cacheEntries = cache.size(),
                    )
                }
            }
            if (current == generation) {
                _state.update { it.copy(processing = false) }
            }
        }
    }

    private fun nextSentenceId(): Int? {
        synchronized(pending) {
            val unfinished = _state.value.sentences.filter { !it.processed }.map { it.id }
            if (unfinished.isEmpty()) return null
            val visible = unfinished.firstOrNull { it in visibleIds }
            if (visible != null) {
                pending.remove(visible)
                return visible
            }
            val next = unfinished.first()
            pending.remove(next)
            return next
        }
    }

    private suspend fun prepareRuntime() {
        try {
            val context = getApplication<Application>()
            lemmas = LemmaDictionary.open(ModelStore.ensureLemmas(context))
            tokenizer = XlmTokenizer.load(ModelStore.tokenizerFile(context))
            val model = ModelStore.installedModel(context)
            if (model == null) {
                _state.update {
                    it.copy(
                        modelReady = false,
                        modelStatus = "Модель E5-small не загружена",
                    )
                }
                return
            }
            embedder = E5Embedder(model, tokenizer!!)
            _state.update {
                it.copy(
                    modelReady = true,
                    modelStatus = "LiteRT E5-small INT8 Dynamic, 128 токенов",
                )
            }
            rebuildEngine()
        } catch (error: Exception) {
            _state.update { it.copy(modelReady = false, modelStatus = "Модель недоступна", error = error.message) }
        }
    }

    private fun restoreDatabase() {
        val file = File(getApplication<Application>().filesDir, "lexicon.sqlite")
        if (file.exists()) {
            try {
                openDatabase(file)
            } catch (error: Exception) {
                _state.update { it.copy(error = error.message) }
            }
        }
        _state.update { it.copy(cacheEntries = cache.size()) }
    }

    private fun openDatabase(file: File) {
        val opened = LexiconDatabase.open(file)
        lexicon?.close()
        lexicon = opened
        val modes = opened.settings.modes.keys.toList().ifEmpty { listOf("strict_3") }
        val mode = if (_state.value.mode in modes) _state.value.mode else opened.settings.defaultMode
        _state.update {
            it.copy(
                lexicon = opened.info,
                availableModes = modes,
                mode = mode,
                status = "База загружена: ${opened.info.lexemeCount} лексем, известных ${opened.info.knownCount}",
                error = null,
            )
        }
        rebuildEngine()
    }

    private fun rebuildEngine() {
        val db = lexicon ?: return
        val dict = lemmas ?: return
        val model = embedder ?: return
        synchronized(this) {
            engine = SubstitutionEngine(db, dict, model, cache, _state.value.mode)
        }
    }

    private fun missingReason(): String {
        return when {
            lexicon == null -> "Сначала загрузите базу SQLite"
            embedder == null -> "Сначала загрузите модель E5"
            else -> "Обработка недоступна"
        }
    }

    private fun extractUrl(raw: String): String? {
        val match = Regex("""https?://\S+""").find(raw)
        return match?.value ?: raw.trim().takeIf { it.isNotBlank() }?.let { normalizeAddress(it) }
    }

    override fun onCleared() {
        processJob?.cancel()
        downloadJob?.cancel()
        embedder?.close()
        lexicon?.close()
        super.onCleared()
    }
}
