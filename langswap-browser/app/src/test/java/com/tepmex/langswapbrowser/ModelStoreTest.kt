package com.tepmex.langswapbrowser

import com.tepmex.langswapbrowser.nlp.ModelStore
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test
import java.io.ByteArrayInputStream
import java.nio.file.Files

class ModelStoreTest {
    @Test
    fun partUrlsStayOnThePublishedSite() {
        assertEquals(6, ModelStore.PART_COUNT)
        assertEquals(
            "https://tepmex.github.io/CloudAgenticCoding/langswap-browser/model/model.part00",
            ModelStore.partUrl(0),
        )
        assertEquals(
            "https://tepmex.github.io/CloudAgenticCoding/langswap-browser/model/model.part05",
            ModelStore.partUrl(5),
        )
    }

    @Test
    fun concatJoinsPartsInOrder() {
        val file = Files.createTempFile("model-parts", ".bin").toFile()
        ModelStore.concat(
            listOf(
                ByteArrayInputStream("one".toByteArray()),
                ByteArrayInputStream("two".toByteArray()),
            ),
            file,
        )
        assertEquals("onetwo", file.readText())
        assertFalse(ModelStore.isValid(file))
        file.delete()
    }
}
