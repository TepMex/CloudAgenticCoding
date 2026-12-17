package com.tepmex.konturdnya

import android.app.Application
import com.tepmex.konturdnya.data.AuthTokenStore
import com.tepmex.konturdnya.data.JournalDatabase
import com.tepmex.konturdnya.data.KonturRepository

class KonturDnyaApp : Application() {
    lateinit var repository: KonturRepository
        private set

    override fun onCreate() {
        super.onCreate()
        repository = KonturRepository(
            tokenStore = AuthTokenStore(this),
            db = JournalDatabase.get(this),
        )
    }
}
