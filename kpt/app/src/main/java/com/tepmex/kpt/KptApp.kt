package com.tepmex.kpt

import android.app.Application
import com.tepmex.kpt.data.ChainRepository
import com.tepmex.kpt.data.KptDatabase
import com.tepmex.kpt.settings.KptSettings

class KptApp : Application() {
    lateinit var repository: ChainRepository
        private set

    lateinit var settings: KptSettings
        private set

    override fun onCreate() {
        super.onCreate()
        settings = KptSettings(this)
        repository = ChainRepository(KptDatabase.create(this).chainDao())
    }
}
