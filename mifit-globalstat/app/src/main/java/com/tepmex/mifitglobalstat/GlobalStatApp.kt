package com.tepmex.mifitglobalstat

import android.app.Application
import com.tepmex.mifitglobalstat.data.AuthTokenStore
import com.tepmex.mifitglobalstat.data.DailySampleStore
import com.tepmex.mifitglobalstat.data.GlobalStatRepository

class GlobalStatApp : Application() {
    lateinit var repository: GlobalStatRepository
        private set

    override fun onCreate() {
        super.onCreate()
        repository = GlobalStatRepository(
            tokenStore = AuthTokenStore(this),
            sampleStore = DailySampleStore(this),
        )
    }
}
