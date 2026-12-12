package com.tepmex.langswapbrowser.data

import android.database.sqlite.SQLiteDatabase
import com.tepmex.langswapbrowser.nlp.Policy
import com.tepmex.langswapbrowser.nlp.TextPrep
import com.tepmex.langswapbrowser.nlp.Vectors
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest

class LexiconDatabase private constructor(
    private val db: SQLiteDatabase,
    val settings: ModelSettings,
    val modelRowId: Long,
    val dimension: Int,
    val info: LexiconInfo,
    private val knownLexemes: Set<Long>,
    private val lexemes: Map<Long, Lexeme>,
    private val aliasLemmas: Set<String>,
    private val candidatesByLemma: Map<String, List<CandidateContext>>,
) {
    fun isAlias(lemma: String): Boolean = lemma in aliasLemmas

    fun candidates(lemma: String): List<CandidateContext> = candidatesByLemma[lemma].orEmpty()

    fun lexeme(id: Long): Lexeme? = lexemes[id]

    fun isKnown(lexemeId: Long): Boolean = lexemeId in knownLexemes

    fun knownIds(): Set<Long> = knownLexemes

    fun close() {
        db.close()
    }

    companion object {
        private val REQUIRED = mapOf(
            "lexemes" to listOf("id", "expression", "pinyin", "meaning"),
            "user_knowledge" to listOf(
                "anki_entry_key", "lexeme_id", "is_known", "reps", "lapses",
                "learning_category", "card_variant", "snapshot_date", "stability", "retrievability",
            ),
            "senses" to listOf("id", "lexeme_id", "label", "definition", "is_reject"),
            "aliases" to listOf("id", "sense_id", "russian_lemma"),
            "contexts" to listOf(
                "id", "sense_id", "alias_id", "source_context_id", "ru_text", "zh_text",
                "target_start", "target_end", "source", "source_aliases", "source_note_id", "source_field",
            ),
            "models" to listOf("id", "model_id", "revision", "dimension", "dtype", "normalized_l2", "settings_json"),
            "embeddings" to listOf("context_id", "model_id", "format", "embedding_text", "vector"),
        )

        fun open(file: File): LexiconDatabase {
            val db = SQLiteDatabase.openDatabase(file.absolutePath, null, SQLiteDatabase.OPEN_READONLY)
            try {
                validate(db)
                return load(db, file)
            } catch (error: Exception) {
                db.close()
                throw error
            }
        }

        fun validate(db: SQLiteDatabase) {
            for ((table, columns) in REQUIRED) {
                val present = mutableSetOf<String>()
                db.rawQuery("PRAGMA table_info($table)", null).use { cursor ->
                    val nameIndex = cursor.getColumnIndex("name")
                    while (cursor.moveToNext()) {
                        present += cursor.getString(nameIndex)
                    }
                }
                if (present.isEmpty()) {
                    throw IllegalArgumentException("В базе нет таблицы $table")
                }
                val missing = columns.filter { it !in present }
                if (missing.isNotEmpty()) {
                    throw IllegalArgumentException("В таблице $table нет столбцов: ${missing.joinToString()}")
                }
            }
        }

        private fun load(db: SQLiteDatabase, file: File): LexiconDatabase {
            var modelRowId = -1L
            var dimension = 0
            var dtype = ""
            var normalized = 0
            var modelId = ""
            var revision = ""
            var settingsJson = ""
            db.rawQuery(
                "SELECT id, model_id, revision, dimension, dtype, normalized_l2, settings_json FROM models ORDER BY id LIMIT 1",
                null,
            ).use { cursor ->
                if (!cursor.moveToFirst()) throw IllegalArgumentException("В базе нет модели эмбеддингов")
                modelRowId = cursor.getLong(0)
                modelId = cursor.getString(1)
                revision = cursor.getString(2)
                dimension = cursor.getInt(3)
                dtype = cursor.getString(4)
                normalized = cursor.getInt(5)
                settingsJson = cursor.getString(6)
            }
            if (dimension != Vectors.DIMENSION) {
                throw IllegalArgumentException("Ожидаются векторы размерности 384, в базе $dimension")
            }
            if (dtype != "float32-le") {
                throw IllegalArgumentException("Ожидается dtype float32-le, в базе $dtype")
            }
            if (normalized != 1) {
                throw IllegalArgumentException("Векторы должны быть L2-нормализованы")
            }
            val settings = parseSettings(settingsJson)

            val lexemes = mutableMapOf<Long, Lexeme>()
            db.rawQuery("SELECT id, expression, pinyin, meaning FROM lexemes", null).use { cursor ->
                while (cursor.moveToNext()) {
                    val id = cursor.getLong(0)
                    lexemes[id] = Lexeme(id, cursor.getString(1), cursor.getString(2), cursor.getString(3))
                }
            }

            val known = mutableSetOf<Long>()
            db.rawQuery("SELECT lexeme_id, is_known FROM user_knowledge", null).use { cursor ->
                while (cursor.moveToNext()) {
                    if (cursor.getInt(1) == 1) known += cursor.getLong(0)
                }
            }

            data class SenseRow(val id: Long, val lexemeId: Long?, val label: String, val reject: Boolean)
            val senses = mutableMapOf<Long, SenseRow>()
            db.rawQuery("SELECT id, lexeme_id, label, is_reject FROM senses", null).use { cursor ->
                while (cursor.moveToNext()) {
                    val lexemeId = if (cursor.isNull(1)) null else cursor.getLong(1)
                    senses[cursor.getLong(0)] = SenseRow(
                        id = cursor.getLong(0),
                        lexemeId = lexemeId,
                        label = cursor.getString(2),
                        reject = cursor.getInt(3) == 1,
                    )
                }
            }

            data class AliasRow(val id: Long, val senseId: Long, val lemma: String)
            val aliases = mutableMapOf<Long, AliasRow>()
            val aliasLemmas = mutableSetOf<String>()
            db.rawQuery("SELECT id, sense_id, russian_lemma FROM aliases", null).use { cursor ->
                while (cursor.moveToNext()) {
                    val lemma = TextPrep.normalizeLemma(
                        cursor.getString(2),
                        settings.lowercase,
                        settings.replaceYo,
                    )
                    aliases[cursor.getLong(0)] = AliasRow(cursor.getLong(0), cursor.getLong(1), lemma)
                    aliasLemmas += lemma
                }
            }

            data class ContextRow(val id: Long, val senseId: Long, val aliasId: Long?)
            val contexts = mutableMapOf<Long, ContextRow>()
            db.rawQuery("SELECT id, sense_id, alias_id FROM contexts", null).use { cursor ->
                while (cursor.moveToNext()) {
                    val aliasId = if (cursor.isNull(2)) null else cursor.getLong(2)
                    contexts[cursor.getLong(0)] = ContextRow(cursor.getLong(0), cursor.getLong(1), aliasId)
                }
            }

            val vectors = mutableMapOf<Long, MutableMap<String, FloatArray>>()
            db.rawQuery(
                "SELECT context_id, format, vector FROM embeddings WHERE model_id = ?",
                arrayOf(modelRowId.toString()),
            ).use { cursor ->
                while (cursor.moveToNext()) {
                    val contextId = cursor.getLong(0)
                    val format = cursor.getString(1)
                    val blob = cursor.getBlob(2)
                    if (blob.size != dimension * 4) continue
                    vectors.getOrPut(contextId) { mutableMapOf() }[format] = Vectors.decode(blob, dimension)
                }
            }

            val byLemma = mutableMapOf<String, MutableList<CandidateContext>>()
            for (context in contexts.values) {
                val aliasId = context.aliasId ?: continue
                val alias = aliases[aliasId] ?: continue
                val sense = senses[context.senseId] ?: continue
                val stored = vectors[context.id] ?: continue
                byLemma.getOrPut(alias.lemma) { mutableListOf() } += CandidateContext(
                    contextId = context.id,
                    senseId = sense.id,
                    label = sense.label,
                    reject = sense.reject,
                    lexemeId = sense.lexemeId,
                    vectors = stored,
                )
            }

            val info = LexiconInfo(
                path = file.absolutePath,
                fingerprint = sha256(file),
                lexemeCount = lexemes.size,
                knownCount = known.size,
                contextCount = contexts.size,
                modelId = modelId,
                revision = revision,
            )
            return LexiconDatabase(
                db = db,
                settings = settings,
                modelRowId = modelRowId,
                dimension = dimension,
                info = info,
                knownLexemes = known,
                lexemes = lexemes,
                aliasLemmas = aliasLemmas,
                candidatesByLemma = byLemma,
            )
        }

        fun parseSettings(json: String): ModelSettings {
            val root = JSONObject(json)
            val aliasMap = mutableMapOf<String, String>()
            root.optJSONObject("alias_map")?.let { obj ->
                val keys = obj.keys()
                while (keys.hasNext()) {
                    val key = keys.next()
                    val normalizedKey = TextPrep.normalizeLemma(key, true, true)
                    aliasMap[normalizedKey] = obj.getString(key)
                }
            }
            val policies = mutableMapOf<String, Policy>()
            root.optJSONObject("policies")?.let { obj ->
                val keys = obj.keys()
                while (keys.hasNext()) {
                    val key = keys.next()
                    val item = obj.getJSONObject(key)
                    val score = if (item.isNull("score")) null else item.getDouble("score").toFloat()
                    policies[key] = Policy(
                        score = score,
                        margin = item.optDouble("margin", 0.0).toFloat(),
                        negativeMargin = item.optDouble("negative_margin", 0.0).toFloat(),
                    )
                }
            }
            val modes = mutableMapOf<String, EnsembleMode>()
            root.optJSONObject("modes")?.let { obj ->
                val keys = obj.keys()
                while (keys.hasNext()) {
                    val key = keys.next()
                    val item = obj.getJSONObject(key)
                    val formats = mutableListOf<String>()
                    val array = item.getJSONArray("formats")
                    for (i in 0 until array.length()) formats += array.getString(i)
                    modes[key] = EnsembleMode(
                        name = key,
                        formats = formats,
                        minVotes = item.optInt("min_votes", formats.size),
                        noAcceptedDissent = item.optBoolean("no_accepted_dissent", true),
                    )
                }
            }
            val formats = mutableMapOf<String, String>()
            root.optJSONObject("formats")?.let { obj ->
                val keys = obj.keys()
                while (keys.hasNext()) {
                    val key = keys.next()
                    formats[key] = obj.getString(key)
                }
            }
            return ModelSettings(
                schemaVersion = root.optString("schema_version", "2.0"),
                aliasMap = aliasMap,
                window = root.optInt("window", 4),
                tokenRegex = root.optString("token_regex", "[а-яё]+"),
                caseInsensitive = root.optBoolean("token_case_insensitive", true),
                lowercase = root.optBoolean("lowercase", true),
                replaceYo = root.optBoolean("replace_yo_with_e", true),
                queryPrefix = root.optString("query_prefix", "query: "),
                maxLength = root.optInt("max_length", 512),
                policies = policies,
                defaultMode = root.optString("default_mode", "strict_3"),
                modes = modes,
                formats = formats,
            )
        }

        fun sha256(file: File): String {
            val digest = MessageDigest.getInstance("SHA-256")
            file.inputStream().use { input ->
                val buffer = ByteArray(64 * 1024)
                while (true) {
                    val read = input.read(buffer)
                    if (read <= 0) break
                    digest.update(buffer, 0, read)
                }
            }
            return digest.digest().joinToString("") { "%02x".format(it) }
        }
    }
}
