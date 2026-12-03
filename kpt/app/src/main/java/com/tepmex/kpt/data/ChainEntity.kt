package com.tepmex.kpt.data

import androidx.room.Entity
import androidx.room.PrimaryKey
import com.tepmex.kpt.domain.Chain
import com.tepmex.kpt.domain.Step

@Entity(tableName = "chains")
data class ChainEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val createdAtMillis: Long,
    val a: String,
    val b: String,
    val c: String,
    val d: String,
    val e: String,
    val f: String,
)

fun ChainEntity.toDomain(): Chain = Chain(
    id = id,
    createdAtMillis = createdAtMillis,
    slots = listOf(a, b, c, d, e, f),
)

fun Chain.toEntity(): ChainEntity {
    val slots = List(Step.entries.size) { index -> this.slots.getOrElse(index) { "" } }
    return ChainEntity(
        id = id,
        createdAtMillis = createdAtMillis,
        a = slots[0],
        b = slots[1],
        c = slots[2],
        d = slots[3],
        e = slots[4],
        f = slots[5],
    )
}
