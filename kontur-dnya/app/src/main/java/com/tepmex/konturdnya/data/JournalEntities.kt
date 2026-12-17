package com.tepmex.konturdnya.data

import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import androidx.room.PrimaryKey

@Entity(tableName = "days")
data class DayEntity(
    @PrimaryKey val localDate: String,
    val wakeEpochSec: Long,
    val syncedAtEpochSec: Long,
)

@Entity(
    tableName = "slots",
    primaryKeys = ["localDate", "slotIndex"],
    foreignKeys = [
        ForeignKey(
            entity = DayEntity::class,
            parentColumns = ["localDate"],
            childColumns = ["localDate"],
            onDelete = ForeignKey.CASCADE,
        ),
    ],
)
data class SlotEntity(
    val localDate: String,
    val slotIndex: Int,
    val activity: String,
)

@Entity(
    tableName = "slot_values",
    primaryKeys = ["localDate", "slotIndex", "valueId"],
    foreignKeys = [
        ForeignKey(
            entity = DayEntity::class,
            parentColumns = ["localDate"],
            childColumns = ["localDate"],
            onDelete = ForeignKey.CASCADE,
        ),
        ForeignKey(
            entity = ValueEntity::class,
            parentColumns = ["id"],
            childColumns = ["valueId"],
            onDelete = ForeignKey.CASCADE,
        ),
    ],
    indices = [Index("valueId")],
)
data class SlotValueEntity(
    val localDate: String,
    val slotIndex: Int,
    val valueId: Long,
)

@Entity(tableName = "value_defs")
data class ValueEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val name: String,
    val position: Int,
)

@Entity(tableName = "activities")
data class ActivityEntity(
    @PrimaryKey val name: String,
    val lastUsedAtEpochSec: Long,
)
