# LangSwap Browser — Specification

## Purpose

LangSwap Browser is an Android reader for web pages. In Reader Mode it replaces selected Russian words with Chinese expressions the reader already knows, using local contextual matching against a user-supplied SQLite lexicon.

## Requirements

1. Browse `http` and `https` pages in a WebView, including back, forward, reload, and address entry.
2. Reader Mode extracts the article text and shows it as readable sentences.
3. Settings can import a SQLite database that follows schema V2.0, and can open the bundled sample database.
4. Russian words are lemmatized locally, mapped through `alias_map`, and matched to `aliases.russian_lemma`.
5. Context scoring uses multilingual E5-small. Inference runs on device with LiteRT, INT8 dynamic quantization, and a 128-token input. The model weights are not inside the APK. At launch the app asks the user to download them; inference starts only after that download.
6. Query vectors are compared with stored 384-dimensional float32 little-endian L2-normalized embeddings.
7. Preprocessing rules, thresholds, and ensemble parameters come from `models.settings_json`.
8. Every matching sense is ranked, including reject senses, before the user-knowledge check. The default ensemble is `strict_3`.
9. Doubtful substitutions are left in Russian. A rejected winner is not replaced by a weaker known label.
10. Tapping a substituted word shows the Chinese expression with pinyin as ruby above it and the translation underneath.
11. Visible sentences are processed first. Substitutions appear asynchronously while reading.
12. The plain-sentence embedding is reused for every candidate in that sentence.
13. Processed sentences are cached. Changing the database or ensemble mode uses a separate cache key.
14. Ensemble evaluation stops early when the required agreement is already impossible.
15. The release APK is published on GitHub Pages.

## Interfaces

- Launcher activity `com.tepmex.langswapbrowser.MainActivity`.
- `VIEW` intents for `http` and `https`, and `SEND` of `text/plain`.
- SQLite import through the system document picker.
- Reader extraction script returns `{title, blocks}`.

### SQLite V2.0

- `lexemes(id, expression, pinyin, meaning)`
- `user_knowledge(anki_entry_key, lexeme_id, is_known, reps, lapses, learning_category, card_variant, snapshot_date, stability, retrievability)`
- `senses(id, lexeme_id, label, definition, is_reject)`
- `aliases(id, sense_id, russian_lemma)`
- `contexts(id, sense_id, alias_id, source_context_id, ru_text, zh_text, target_start, target_end, source, source_aliases, source_note_id, source_field)`
- `models(id, model_id, revision, dimension, dtype, normalized_l2, settings_json)`
- `embeddings(context_id, model_id, format, embedding_text, vector BLOB)`

## Data model

The imported database stays in app storage. Page results are cached by database fingerprint, ensemble mode, and sentence text. The tokenizer and lemma dictionary ship with the app. The LiteRT model is stored in app files only after the user downloads it.

A lexeme is treated as known when at least one `user_knowledge` row for it has `is_known = 1`.

## UI / UX

- Browser chrome: address field, open, back, forward, reload, Reader Mode, settings.
- Reader Mode keeps only the settings icon and the back-to-page icon visible, and shows sentences immediately while replacing words as processing finishes.
- The word sheet shows the Chinese expression, pinyin as ruby above the characters, and the translation under the word.
- On launch, if the model is missing, the browser shows a prompt with a download button. Nothing is fetched until the user taps it.
- Settings show model status, the same download action, database summary, import, sample database, sample article, ensemble mode, text size, and cache clearing.

## Out of scope

- Cloud language APIs.
- Editing the imported lexicon.
- Sync with Anki.
- Translation of whole sentences.
- Accounts and remote storage.

## Acceptance criteria

- A V2.0 database can be imported and rejected when required tables are missing.
- Reader Mode displays extracted sentences and can substitute known Chinese expressions.
- Tapping a substitution shows pinyin as ruby above the word and the translation underneath.
- Reader Mode shows only the settings icon and the back-to-page icon.
- Ranking includes reject senses and applies the knowledge check only after the ensemble decision.
- Default processing uses `strict_3`.
- Unit tests cover window cropping, ranking, cascade early stop, vector decoding, and tokenization.
- The release build produces a sideload-signed APK that does not contain the E5 weights.
- Starting the app without a downloaded model shows the download prompt and does not begin the transfer by itself.
