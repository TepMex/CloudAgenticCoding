package com.tepmex.kpt.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DiaryActionsTest {
    @Test
    fun stepCopyIsTheAbcdefModel() {
        assertEquals(
            listOf(
                "A" to ("Activating event" to "Ситуация, возникновение желания"),
                "B" to ("Beliefs" to "Автоматические мысли и убеждения"),
                "C" to ("Consequences" to "Эмоциональная и поведенческая реакция"),
                "D" to ("Disputation" to "Критическая проверка убеждения"),
                "E" to ("Effective new belief" to "Альтернативное рациональное убеждение"),
                "F" to ("Follow-up" to "Фактический результат и последующая оценка решения"),
            ),
            Step.entries.map { it.name to (it.english to it.russian) },
        )
    }

    @Test
    fun blankStepDoesNotAdvance() {
        val draft = DiaryActions.edit(Draft(), " \n\t ")
        assertEquals(SaveResult.Blank, DiaryActions.save(draft))
        assertEquals(0, draft.index)
        assertEquals(CenterAction.SaveDisabled, centerAction(Tab.Capture, draft))
    }

    @Test
    fun centerAdvancesAndArrowsRevisitWithoutSkipping() {
        var draft = Draft()
        assertFalse(DiaryActions.canBack(draft))
        assertFalse(DiaryActions.canForward(draft))
        assertNull(DiaryActions.back(draft))
        assertNull(DiaryActions.forward(draft))

        draft = DiaryActions.edit(draft, "  situation  ")
        val savedA = DiaryActions.save(draft) as SaveResult.Advanced
        draft = savedA.draft
        assertEquals("situation", draft.slots[0])
        assertEquals("", draft.slots[1])
        assertEquals(1, draft.index)
        assertEquals(1, draft.reached)
        assertTrue(DiaryActions.canBack(draft))
        assertFalse(DiaryActions.canForward(draft))
        assertNull(DiaryActions.forward(draft))
        assertNull(DiaryActions.jump(draft, 2))

        draft = DiaryActions.back(draft)!!
        assertEquals(0, draft.index)
        assertEquals("situation", draft.slots[0])
        assertTrue(DiaryActions.canForward(draft))

        draft = DiaryActions.forward(draft)!!
        assertEquals(1, draft.index)
        draft = DiaryActions.edit(draft, "belief")
        draft = (DiaryActions.save(draft) as SaveResult.Advanced).draft
        assertEquals("belief", draft.slots[1])
        assertEquals(2, draft.index)
        assertEquals(2, draft.reached)
    }

    @Test
    fun advanceKeepsTextAlreadyTypedOnTheNextStep() {
        val draft = Draft(
            slots = listOf("a", "kept", "", "", "", ""),
            index = 0,
            reached = 1,
            epoch = 4,
        )
        val advanced = DiaryActions.save(DiaryActions.edit(draft, "a2")) as SaveResult.Advanced
        assertEquals(listOf("a2", "kept", "", "", "", ""), advanced.draft.slots)
        assertEquals(1, advanced.draft.index)
        assertEquals(5, advanced.draft.epoch)
    }

    @Test
    fun sixSavesCommitTheTrimmedChain() {
        var draft = Draft()
        val texts = listOf(" a ", "b", "c", "d", "e", " f ")
        for (index in 0..4) {
            draft = DiaryActions.edit(draft, texts[index])
            draft = (DiaryActions.save(draft) as SaveResult.Advanced).draft
            assertEquals(index + 1, draft.index)
        }
        draft = DiaryActions.edit(draft, texts[5])
        val ready = DiaryActions.save(draft) as SaveResult.Ready
        assertEquals(listOf("a", "b", "c", "d", "e", "f"), ready.draft.slots)
        assertEquals(5, ready.draft.index)
    }

    @Test
    fun clearedEarlierStepBlocksTheCommit() {
        val broken = Draft(
            slots = listOf(" ", "b", "c", "d", "e", "f"),
            index = 5,
            reached = 5,
        )
        assertEquals(SaveResult.Blank, DiaryActions.save(Draft(index = 5, reached = 5)))
        val need = DiaryActions.save(broken) as SaveResult.NeedStep
        assertEquals(Step.A, need.step)
        assertEquals(0, need.draft.index)
        assertEquals("", need.draft.slots[0])
        assertEquals("b", need.draft.slots[1])
    }

    @Test
    fun leavingAStepTrimsItAndEditDoesNotBumpEpoch() {
        val edited = DiaryActions.edit(Draft(epoch = 2), "  hello  ")
        assertEquals(2, edited.epoch)
        assertEquals("  hello  ", edited.slots[0])

        val jumped = DiaryActions.jump(
            Draft(slots = listOf("  a  ", "", "", "", "", ""), index = 0, reached = 1, epoch = 2),
            1,
        )!!
        assertEquals("a", jumped.slots[0])
        assertEquals(1, jumped.index)
        assertEquals(3, jumped.epoch)
    }

    @Test
    fun resetClearsTheDraftAndBumpsEpoch() {
        val dirty = Draft(slots = listOf("a", "", "", "", "", ""), index = 1, reached = 1, epoch = 3)
        assertFalse(dirty.isPristine())
        val fresh = DiaryActions.reset(dirty)
        assertTrue(fresh.isPristine())
        assertEquals(4, fresh.epoch)
        assertTrue(DiaryActions.reset(Draft()).isPristine())
    }

    @Test
    fun centerAndTabsFollowTheMenu() {
        assertEquals(CenterAction.SaveDisabled, centerAction(Tab.Capture, Draft()))
        assertEquals(
            CenterAction.Save,
            centerAction(Tab.Capture, Draft(slots = listOf("a", "", "", "", "", ""))),
        )
        assertEquals(
            CenterAction.Finish,
            centerAction(
                Tab.Capture,
                Draft(slots = listOf("a", "b", "c", "d", "e", "f"), index = 5, reached = 5),
            ),
        )
        assertEquals(
            CenterAction.FinishDisabled,
            centerAction(Tab.Capture, Draft(index = 5, reached = 5)),
        )
        assertEquals(
            CenterAction.OpenCapture,
            centerAction(Tab.Chains, Draft(slots = listOf("a", "", "", "", "", ""))),
        )
        assertEquals(CenterAction.OpenCapture, centerAction(Tab.Settings, Draft()))

        assertEquals(Tab.Capture, tabForRoute(null))
        assertEquals(Tab.Capture, tabForRoute(Routes.CAPTURE))
        assertEquals(Tab.Chains, tabForRoute(Routes.CHAINS))
        assertEquals(Tab.Settings, tabForRoute(Routes.SETTINGS))
        assertEquals(Tab.Capture, tabForRoute("other"))
    }

    @Test
    fun formatChainKeepsBothLanguagesAndLineBreaks() {
        val text = formatChain(
            slots = listOf("line1\n\nline2", "b", "c", "d", "e", "f"),
            stamp = "3 дек. 2026, 18:40",
        )
        assertEquals(
            """
            КПТ
            3 дек. 2026, 18:40

            A — Activating event
            Ситуация, возникновение желания
            line1

            line2

            B — Beliefs
            Автоматические мысли и убеждения
            b

            C — Consequences
            Эмоциональная и поведенческая реакция
            c

            D — Disputation
            Критическая проверка убеждения
            d

            E — Effective new belief
            Альтернативное рациональное убеждение
            e

            F — Follow-up
            Фактический результат и последующая оценка решения
            f
            """.trimIndent(),
            text,
        )
    }
}
