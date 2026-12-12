package com.tepmex.langswapbrowser.nlp

import org.tensorflow.lite.Interpreter
import java.io.File

interface TextEmbedder {
    fun embed(text: String): FloatArray
}

class E5Embedder(
    modelFile: File,
    private val tokenizer: XlmTokenizer,
) : TextEmbedder, AutoCloseable {
    private val interpreter: Interpreter = Interpreter(modelFile)
    private val lock = Any()

    override fun embed(text: String): FloatArray {
        val encoded = tokenizer.encode(text, XlmTokenizer.SEQ_LEN)
        val ids = Array(1) { IntArray(XlmTokenizer.SEQ_LEN) { encoded.ids[it] } }
        val mask = Array(1) { IntArray(XlmTokenizer.SEQ_LEN) { encoded.mask[it] } }
        val output = Array(1) { FloatArray(Vectors.DIMENSION) }
        synchronized(lock) {
            interpreter.runForMultipleInputsOutputs(arrayOf(ids, mask), mapOf(0 to output))
        }
        return Vectors.l2Normalize(output[0])
    }

    override fun close() {
        interpreter.close()
    }
}
