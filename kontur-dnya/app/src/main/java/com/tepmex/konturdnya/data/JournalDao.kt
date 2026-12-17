package com.tepmex.konturdnya.data

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import kotlinx.coroutines.flow.Flow

@Dao
interface JournalDao {
    @Query("SELECT * FROM days ORDER BY localDate DESC")
    fun observeDays(): Flow<List<DayEntity>>

    @Query("SELECT * FROM activities ORDER BY lastUsedAtEpochSec DESC")
    fun observeActivities(): Flow<List<ActivityEntity>>

    @Query("SELECT * FROM value_defs ORDER BY position ASC, id ASC")
    fun observeValues(): Flow<List<ValueEntity>>

    @Query("SELECT * FROM slots WHERE localDate = :date")
    fun observeSlots(date: String): Flow<List<SlotEntity>>

    @Query("SELECT * FROM slot_values WHERE localDate = :date")
    fun observeSlotValues(date: String): Flow<List<SlotValueEntity>>

    @Query(
        "INSERT INTO days(localDate, wakeEpochSec, syncedAtEpochSec) " +
            "VALUES(:date, :wakeEpochSec, :syncedAtEpochSec) " +
            "ON CONFLICT(localDate) DO UPDATE SET " +
            "wakeEpochSec = :wakeEpochSec, syncedAtEpochSec = :syncedAtEpochSec",
    )
    suspend fun upsertDay(date: String, wakeEpochSec: Long, syncedAtEpochSec: Long)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertSlot(slot: SlotEntity)

    @Query("SELECT * FROM slots WHERE localDate = :date AND slotIndex = :index")
    suspend fun slot(date: String, index: Int): SlotEntity?

    @Query("DELETE FROM slots WHERE localDate = :date AND slotIndex = :index")
    suspend fun deleteSlot(date: String, index: Int)

    @Query("SELECT COUNT(*) FROM slot_values WHERE localDate = :date AND slotIndex = :index")
    suspend fun slotValueCount(date: String, index: Int): Int

    @Query("DELETE FROM slot_values WHERE localDate = :date AND slotIndex = :index")
    suspend fun clearSlotValues(date: String, index: Int)

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun insertSlotValues(rows: List<SlotValueEntity>)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertActivity(activity: ActivityEntity)

    @Insert
    suspend fun insertValue(value: ValueEntity): Long

    @Query("UPDATE value_defs SET name = :name WHERE id = :id")
    suspend fun renameValue(id: Long, name: String)

    @Query("DELETE FROM value_defs WHERE id = :id")
    suspend fun deleteValue(id: Long)

    @Query("SELECT COALESCE(MAX(position), -1) FROM value_defs")
    suspend fun maxValuePosition(): Int

    @Query("SELECT localDate FROM days")
    suspend fun allDates(): List<String>

    @Query("SELECT * FROM days ORDER BY localDate ASC")
    suspend fun allDays(): List<DayEntity>

    @Query("SELECT * FROM slots")
    suspend fun allSlots(): List<SlotEntity>

    @Query("SELECT * FROM slot_values")
    suspend fun allSlotValues(): List<SlotValueEntity>

    @Query("SELECT * FROM value_defs ORDER BY position ASC, id ASC")
    suspend fun allValues(): List<ValueEntity>

    @Query("SELECT name FROM activities")
    suspend fun allActivityNames(): List<String>
}
