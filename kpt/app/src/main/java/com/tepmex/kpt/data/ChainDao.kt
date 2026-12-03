package com.tepmex.kpt.data

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.Query
import kotlinx.coroutines.flow.Flow

@Dao
interface ChainDao {
    @Query("SELECT * FROM chains ORDER BY createdAtMillis DESC, id DESC")
    fun observe(): Flow<List<ChainEntity>>

    @Insert
    suspend fun insert(entity: ChainEntity): Long

    @Query("DELETE FROM chains WHERE id = :id")
    suspend fun delete(id: Long)

    @Query("DELETE FROM chains")
    suspend fun deleteAll()
}
