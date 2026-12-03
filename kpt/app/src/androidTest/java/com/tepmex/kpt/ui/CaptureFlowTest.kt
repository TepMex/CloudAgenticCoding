package com.tepmex.kpt.ui

import android.graphics.Bitmap
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.ExperimentalTestApi
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isRoot
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.tepmex.kpt.MainActivity
import java.io.File
import java.io.FileOutputStream
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class CaptureFlowTest {
    @get:Rule
    val rule = createAndroidComposeRule<MainActivity>()

    @Test
    fun captureChainShowsBothLanguagesAndKeepsTheText() {
        rule.onNodeWithText("A — Activating event").assertIsDisplayed()
        rule.onNodeWithText("Ситуация, возникновение желания").assertIsDisplayed()
        rule.onNodeWithContentDescription("Предыдущий шаг").assertIsNotEnabled()
        rule.onNodeWithContentDescription("Следующий шаг").assertIsNotEnabled()
        rule.onNodeWithContentDescription("Сохранить, нет текста").assertIsNotEnabled()

        rule.onNodeWithContentDescription("Настройки").performClick()
        rule.onNodeWithText("Клавиатура сразу").performClick()
        rule.onNodeWithContentDescription("К записи").performClick()
        shot("01-step-a")

        enter("Встреча отменилась")
        rule.onNodeWithContentDescription("Сохранить шаг").performClick()
        rule.onNodeWithText("B — Beliefs").assertIsDisplayed()
        rule.onNodeWithText("Автоматические мысли и убеждения").assertIsDisplayed()
        rule.onNodeWithContentDescription("Предыдущий шаг").assertIsEnabled()
        rule.onNodeWithContentDescription("Следующий шаг").assertIsNotEnabled()
        shot("02-step-b")

        rule.onNodeWithContentDescription("Предыдущий шаг").performClick()
        rule.onNodeWithText("Встреча отменилась").assertIsDisplayed()
        rule.onNodeWithText("A — Activating event").assertIsDisplayed()
        shot("03-edit-a")

        rule.onNodeWithContentDescription("Следующий шаг").performClick()
        rule.onNodeWithText("B — Beliefs").assertIsDisplayed()

        enter("Меня не уважают")
        rule.onNodeWithContentDescription("Сохранить шаг").performClick()
        enter("Обида, ушёл")
        rule.onNodeWithContentDescription("Сохранить шаг").performClick()
        rule.onNodeWithText("D — Disputation").assertIsDisplayed()
        rule.onNodeWithText("Критическая проверка убеждения").assertIsDisplayed()
        enter("Отмена могла быть не про меня")
        rule.onNodeWithContentDescription("Сохранить шаг").performClick()
        enter("Я не знаю причину")
        rule.onNodeWithContentDescription("Сохранить шаг").performClick()
        rule.onNodeWithText("F — Follow-up").assertIsDisplayed()
        rule.onNodeWithText("Фактический результат и последующая оценка решения").assertIsDisplayed()
        rule.onNodeWithContentDescription("Завершить, нет текста").assertIsNotEnabled()
        enter("Стало спокойнее")
        shot("04-step-f")
        rule.onNodeWithContentDescription("Завершить цепочку").performClick()

        waitFor("Цепочка сохранена")
        rule.onNodeWithText("A — Activating event").assertIsDisplayed()
        rule.onNodeWithContentDescription("Предыдущий шаг").assertIsNotEnabled()

        rule.onNodeWithContentDescription("Записи").performClick()
        rule.onNodeWithText("Встреча отменилась").assertIsDisplayed()
        exists("A — Activating event")
        exists("Ситуация, возникновение желания")
        exists("F — Follow-up")
        exists("Фактический результат и последующая оценка решения")
        exists("Стало спокойнее")
        shot("05-chain")

        rule.onNodeWithText("Скопировать").performScrollTo().performClick()
        waitFor("Скопировано")

        rule.onNodeWithText("Удалить").performScrollTo().performClick()
        rule.onNodeWithText("Удалить цепочку?").assertIsDisplayed()
        rule.onNodeWithText("Отмена").performClick()
        exists("Встреча отменилась")
    }

    private fun enter(text: String) {
        rule.onNode(hasSetTextAction()).performTextInput(text)
    }

    private fun waitFor(text: String) {
        rule.waitUntil(timeoutMillis = 5_000) {
            rule.onAllNodesWithText(text).fetchSemanticsNodes().isNotEmpty()
        }
        rule.onNodeWithText(text).assertIsDisplayed()
    }

    @OptIn(ExperimentalTestApi::class)
    private fun exists(text: String) {
        rule.waitUntilExactlyOneExists(hasText(text))
    }

    private fun shot(name: String) {
        val bitmap = rule.onNode(isRoot()).captureToImage().asAndroidBitmap()
        val dir = InstrumentationRegistry.getInstrumentation().targetContext.filesDir
        FileOutputStream(File(dir, "$name.png")).use { out ->
            bitmap.compress(Bitmap.CompressFormat.PNG, 100, out)
        }
    }
}
