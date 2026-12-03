package com.tepmex.kpt.data

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase

@Database(entities = [ChainEntity::class], version = 1, exportSchema = false)
abstract class KptDatabase : RoomDatabase() {
    abstract fun chainDao(): ChainDao

    companion object {
        fun create(context: Context): KptDatabase =
            Room.databaseBuilder(context, KptDatabase::class.java, "kpt.db")
                .setJournalMode(JournalMode.WRITE_AHEAD_LOGGING)
                .build()
    }
}
