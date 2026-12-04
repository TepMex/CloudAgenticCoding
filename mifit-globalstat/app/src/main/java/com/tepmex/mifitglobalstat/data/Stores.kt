package com.tepmex.mifitglobalstat.data

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import com.tepmex.mifitglobalstat.domain.DailySample
import com.tepmex.mifitglobalstat.domain.DailySampleCodec
import com.tepmex.mifitglobalstat.mi.AuthToken
import java.io.File

class AuthTokenStore(context: Context) {
    private val prefs: SharedPreferences

    init {
        val masterKey = MasterKey.Builder(context)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build()
        prefs = EncryptedSharedPreferences.create(
            context,
            "mifit_globalstat_auth",
            masterKey,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
        )
    }

    fun load(): AuthToken? = AuthToken.fromJson(prefs.getString(KEY_TOKEN, null))

    fun save(token: AuthToken) {
        prefs.edit().putString(KEY_TOKEN, token.toJson()).apply()
    }

    fun clear() {
        prefs.edit().remove(KEY_TOKEN).apply()
    }

    companion object {
        private const val KEY_TOKEN = "auth_token_json"
    }
}

class DailySampleStore(context: Context) {
    private val file = File(context.filesDir, "daily_samples.json")

    fun load(): List<DailySample> {
        if (!file.exists()) return emptyList()
        return runCatching { DailySampleCodec.decode(file.readText()) }.getOrDefault(emptyList())
    }

    fun save(samples: List<DailySample>) {
        file.writeText(DailySampleCodec.encode(samples))
    }

    fun clear() {
        file.delete()
    }
}
