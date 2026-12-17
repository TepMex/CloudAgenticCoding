package com.tepmex.reka

import android.app.Application
import com.tepmex.reka.data.BoardRepository
import java.io.File

class RekaApp : Application() {
    lateinit var repository: BoardRepository
        private set

    override fun onCreate() {
        super.onCreate()
        repository = BoardRepository(File(filesDir, "reka-board.json"))
    }
}
