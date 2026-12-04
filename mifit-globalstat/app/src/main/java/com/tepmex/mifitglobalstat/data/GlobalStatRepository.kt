package com.tepmex.mifitglobalstat.data

import com.tepmex.mifitglobalstat.domain.DailyAggregateParser
import com.tepmex.mifitglobalstat.domain.DailySample
import com.tepmex.mifitglobalstat.domain.SampleMerge
import com.tepmex.mifitglobalstat.domain.SyncWindow
import com.tepmex.mifitglobalstat.mi.AuthException
import com.tepmex.mifitglobalstat.mi.AuthToken
import com.tepmex.mifitglobalstat.mi.BrowserLoginSession
import com.tepmex.mifitglobalstat.mi.DeviceUntrustedException
import com.tepmex.mifitglobalstat.mi.MiAuth
import com.tepmex.mifitglobalstat.mi.MiConstants
import com.tepmex.mifitglobalstat.mi.MiHealthClient
import java.time.LocalDate
import java.time.ZoneId
import java.time.temporal.ChronoUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.withContext
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

data class SyncResult(
    val days: Int,
    val message: String,
)

class GlobalStatRepository(
    private val tokenStore: AuthTokenStore,
    private val sampleStore: DailySampleStore,
    private val auth: MiAuth = MiAuth(),
) {
    private val _samples = MutableStateFlow(sampleStore.load())
    val samples: StateFlow<List<DailySample>> = _samples.asStateFlow()

    fun currentToken(): AuthToken? = tokenStore.load()?.also { auth.restore(it) }

    fun isSignedIn(): Boolean = currentToken()?.isAuthenticated == true

    suspend fun startBrowserLogin(): BrowserLoginSession = auth.startBrowserLoginSession()

    suspend fun completeBrowserLogin(
        session: BrowserLoginSession,
        region: String,
    ): AuthToken {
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
            tokenStore.save(
                auth.token.copy(
                    region = region,
                    username = username,
                ),
            )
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
        sampleStore.clear()
        _samples.value = emptyList()
    }

    /**
     * Pull daily steps, calories, and sleep from 1 January twelve years ago
     * through today, in 30-day windows. Each window is saved before the next
     * starts, and [onProgress] receives `yyyy-MM` of the window start.
     */
    suspend fun sync(
        zone: ZoneId = ZoneId.systemDefault(),
        today: LocalDate = LocalDate.now(zone),
        onProgress: (String) -> Unit = {},
    ): SyncResult = withContext(Dispatchers.IO) {
        val token = currentToken() ?: throw AuthException("Not signed in")
        if (!token.isAuthenticated) throw AuthException("Not signed in")
        val uid = token.userId.toLongOrNull()
            ?: throw AuthException("Invalid user id in token")
        val client = MiHealthClient(token, auth)
        var samples = _samples.value
        val from = SyncWindow.start(today)
        for ((chunkStart, chunkEnd) in SyncWindow.chunks(from, today)) {
            onProgress("%04d-%02d".format(chunkStart.year, chunkStart.monthValue))
            val startSec = chunkStart.atStartOfDay(zone).toEpochSecond()
            val endSec = chunkEnd.plusDays(1).atStartOfDay(zone).toEpochSecond() - 1
            val limit = ChronoUnit.DAYS.between(chunkStart, chunkEnd).toInt() + 1
            val steps = client.fetchAggregatedItems(
                uid,
                MiConstants.DATA_KEY_STEPS,
                startSec,
                endSec,
                limit,
            )
            val calories = client.fetchAggregatedItems(
                uid,
                MiConstants.DATA_KEY_CALORIES,
                startSec,
                endSec,
                limit,
            )
            val sleep = client.fetchAggregatedItems(
                uid,
                MiConstants.DATA_KEY_SLEEP,
                startSec,
                endSec,
                limit,
            )
            samples = SampleMerge.apply(
                existing = samples,
                range = chunkStart..chunkEnd,
                steps = DailyAggregateParser.latestSteps(steps, zone),
                calories = DailyAggregateParser.latestCalories(calories, zone),
                sleep = DailyAggregateParser.latestSleep(sleep, zone),
            )
            sampleStore.save(samples)
            _samples.value = samples
            tokenStore.save(auth.token.takeIf { it.isAuthenticated } ?: token)
        }
        SyncResult(samples.size, "Синхронизировано дней: ${samples.size}")
    }

    companion object {
        val regions = listOf("ru", "cn")
        val defaultRegion = MiConstants.REGION_TAG_DEFAULT
    }
}
