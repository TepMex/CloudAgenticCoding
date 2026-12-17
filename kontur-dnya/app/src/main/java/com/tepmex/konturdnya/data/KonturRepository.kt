package com.tepmex.konturdnya.data

import androidx.room.withTransaction
import com.tepmex.konturdnya.domain.ActivityCatalog
import com.tepmex.konturdnya.domain.ActivityCommit
import com.tepmex.konturdnya.domain.DayDocument
import com.tepmex.konturdnya.domain.DayGrid
import com.tepmex.konturdnya.domain.DayPolicy
import com.tepmex.konturdnya.domain.JournalMarkdown
import com.tepmex.konturdnya.domain.SleepRecordParser
import com.tepmex.konturdnya.domain.SlotContent
import com.tepmex.konturdnya.domain.ValueNameCheck
import com.tepmex.konturdnya.domain.ValueNames
import com.tepmex.konturdnya.domain.ValueRef
import com.tepmex.konturdnya.mi.AuthException
import com.tepmex.konturdnya.mi.AuthToken
import com.tepmex.konturdnya.mi.BrowserLoginSession
import com.tepmex.konturdnya.mi.DeviceUntrustedException
import com.tepmex.konturdnya.mi.MiAuth
import com.tepmex.konturdnya.mi.MiConstants
import com.tepmex.konturdnya.mi.MiHealthClient
import java.time.LocalDate
import java.time.ZoneId
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.combine

data class CatalogSnapshot(
    val days: List<DayEntity>,
    val activities: List<String>,
    val values: List<ValueRef>,
)

data class SyncOutcome(
    val localDate: String,
    val wakeEpochSec: Long,
)

sealed interface SlotWrite {
    data object Ok : SlotWrite
    data object Archived : SlotWrite
    data object TooLong : SlotWrite
    data object MissingDay : SlotWrite
}

class KonturRepository(
    private val tokenStore: AuthTokenStore,
    private val db: JournalDatabase,
    private val auth: MiAuth = MiAuth(),
) {
    private val dao = db.journalDao()

    fun currentToken(): AuthToken? = tokenStore.load()?.also { auth.restore(it) }

    fun isSignedIn(): Boolean = currentToken()?.isAuthenticated == true

    fun observeCatalog(): Flow<CatalogSnapshot> = combine(
        dao.observeDays(),
        dao.observeActivities(),
        dao.observeValues(),
    ) { days, activities, values ->
        CatalogSnapshot(
            days = days,
            activities = activities.map { it.name },
            values = values.map { ValueRef(it.id, it.name) },
        )
    }

    fun observeDaySlots(date: String): Flow<Map<Int, SlotContent>> = combine(
        dao.observeSlots(date),
        dao.observeSlotValues(date),
    ) { slots, links -> mergeSlots(slots, links) }

    suspend fun startBrowserLogin(): BrowserLoginSession = auth.startBrowserLoginSession()

    suspend fun completeBrowserLogin(session: BrowserLoginSession, region: String): AuthToken {
        val token = auth.awaitBrowserLogin(session, region)
        tokenStore.save(token)
        return token
    }

    suspend fun loginWithPassToken(
        passToken: String,
        userId: String,
        region: String,
        deviceId: String = "",
    ): AuthToken {
        val token = auth.loginWithPassToken(passToken, userId, region, deviceId)
        tokenStore.save(token)
        return token
    }

    suspend fun login(username: String, password: String, region: String): AuthToken {
        return try {
            val token = auth.login(username, password, region)
            tokenStore.save(token)
            token
        } catch (e: DeviceUntrustedException) {
            tokenStore.save(auth.token.copy(region = region, username = username))
            throw e
        }
    }

    suspend fun sendSmsCode(): String = auth.sendVerificationCode()

    suspend fun confirmSms(code: String): AuthToken {
        val token = auth.loginWithVerificationCode(code)
        tokenStore.save(token)
        return token
    }

    fun signOut() {
        auth.clear()
        tokenStore.clear()
    }

    suspend fun syncWake(
        nowEpochSec: Long = System.currentTimeMillis() / 1000L,
        zone: ZoneId,
        days: Int = 3,
    ): SyncOutcome {
        val token = currentToken() ?: throw AuthException("Нет входа")
        if (!token.isAuthenticated) throw AuthException("Нет входа")
        val uid = token.userId.toLongOrNull() ?: throw AuthException("В токене нет user id")
        val client = MiHealthClient(token, auth)
        val records = client.fetchSleepRecords(uid, days = days, nowEpochSec = nowEpochSec)
        tokenStore.save(auth.token.takeIf { it.isAuthenticated } ?: token)
        val choice = SleepRecordParser.chooseWake(records, nowEpochSec)
            ?: throw IllegalStateException("В данных Mi Fitness нет времени пробуждения за последние $days дн.")
        val date = DayGrid.wakeLocalDate(choice.wakeEpochSec, zone).toString()
        dao.upsertDay(date, choice.wakeEpochSec, nowEpochSec)
        return SyncOutcome(date, choice.wakeEpochSec)
    }

    suspend fun setActivity(
        date: String,
        index: Int,
        raw: String,
        nowEpochSec: Long = System.currentTimeMillis() / 1000L,
    ): SlotWrite {
        if (!validSlot(index)) return SlotWrite.MissingDay
        return db.withTransaction {
            val dates = dao.allDates()
            if (date !in dates) return@withTransaction SlotWrite.MissingDay
            if (!DayPolicy.isEditable(date, dates)) return@withTransaction SlotWrite.Archived
            when (val commit = ActivityCatalog.resolve(raw, dao.allActivityNames())) {
                ActivityCommit.Clear -> {
                    if (dao.slotValueCount(date, index) == 0) {
                        dao.deleteSlot(date, index)
                    } else {
                        dao.upsertSlot(SlotEntity(date, index, ""))
                    }
                    SlotWrite.Ok
                }
                ActivityCommit.TooLong -> SlotWrite.TooLong
                is ActivityCommit.Keep -> {
                    dao.upsertActivity(ActivityEntity(commit.name, nowEpochSec))
                    dao.upsertSlot(SlotEntity(date, index, commit.name))
                    SlotWrite.Ok
                }
            }
        }
    }

    suspend fun setValues(date: String, index: Int, valueIds: Set<Long>): SlotWrite {
        if (!validSlot(index)) return SlotWrite.MissingDay
        return db.withTransaction {
            val dates = dao.allDates()
            if (date !in dates) return@withTransaction SlotWrite.MissingDay
            if (!DayPolicy.isEditable(date, dates)) return@withTransaction SlotWrite.Archived
            val known = dao.allValues().map { it.id }.toSet()
            val clean = valueIds.filter { it in known }
            dao.clearSlotValues(date, index)
            if (clean.isEmpty()) {
                val slot = dao.slot(date, index)
                if (slot == null || slot.activity.isBlank()) dao.deleteSlot(date, index)
                return@withTransaction SlotWrite.Ok
            }
            if (dao.slot(date, index) == null) {
                dao.upsertSlot(SlotEntity(date, index, ""))
            }
            dao.insertSlotValues(clean.map { SlotValueEntity(date, index, it) })
            SlotWrite.Ok
        }
    }

    suspend fun addValue(raw: String): ValueNameCheck {
        val existing = dao.allValues()
        val check = ValueNames.validate(raw, existing.map { it.name })
        if (check !is ValueNameCheck.Ok) return check
        dao.insertValue(ValueEntity(name = check.name, position = dao.maxValuePosition() + 1))
        return check
    }

    suspend fun renameValue(id: Long, raw: String): ValueNameCheck {
        val existing = dao.allValues()
        if (existing.none { it.id == id }) return ValueNameCheck.Blank
        val check = ValueNames.validate(raw, existing.filter { it.id != id }.map { it.name })
        if (check !is ValueNameCheck.Ok) return check
        dao.renameValue(id, check.name)
        return check
    }

    suspend fun deleteValue(id: Long) {
        dao.deleteValue(id)
    }

    suspend fun markdownFor(date: String, zone: ZoneId): String {
        val day = dao.allDays().firstOrNull { it.localDate == date } ?: return ""
        return JournalMarkdown.renderDay(
            date = LocalDate.parse(date),
            wakeEpochSec = day.wakeEpochSec,
            zone = zone,
            slots = mergeSlots(
                dao.allSlots().filter { it.localDate == date },
                dao.allSlotValues().filter { it.localDate == date },
            ),
            valuesInOrder = dao.allValues().map { ValueRef(it.id, it.name) },
        )
    }

    suspend fun markdownAll(zone: ZoneId): String {
        val values = dao.allValues().map { ValueRef(it.id, it.name) }
        val slots = dao.allSlots().groupBy { it.localDate }
        val links = dao.allSlotValues().groupBy { it.localDate }
        val docs = dao.allDays().map { day ->
            DayDocument(
                date = LocalDate.parse(day.localDate),
                wakeEpochSec = day.wakeEpochSec,
                slots = mergeSlots(slots[day.localDate].orEmpty(), links[day.localDate].orEmpty()),
            )
        }
        return JournalMarkdown.renderAll(docs, values, zone)
    }

    private fun mergeSlots(slots: List<SlotEntity>, links: List<SlotValueEntity>): Map<Int, SlotContent> {
        val byIndex = slots.associateBy { it.slotIndex }
        val valuesByIndex = links.groupBy { it.slotIndex }
        return (byIndex.keys + valuesByIndex.keys).associateWith { index ->
            SlotContent(
                activity = byIndex[index]?.activity.orEmpty(),
                valueIds = valuesByIndex[index].orEmpty().map { it.valueId }.toSet(),
            )
        }
    }

    private fun validSlot(index: Int): Boolean = index in 0 until DayGrid.SLOT_COUNT

    companion object {
        val regions = listOf("ru", "cn")
        val defaultRegion = MiConstants.REGION_TAG_DEFAULT
    }
}
