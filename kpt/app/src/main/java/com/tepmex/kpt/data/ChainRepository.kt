package com.tepmex.kpt.data

import com.tepmex.kpt.domain.Chain
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

class ChainRepository(private val dao: ChainDao) {
    fun observe(): Flow<List<Chain>> = dao.observe().map { rows -> rows.map { it.toDomain() } }

    suspend fun insert(slots: List<String>, createdAtMillis: Long) {
        dao.insert(
            Chain(
                id = 0,
                createdAtMillis = createdAtMillis,
                slots = slots,
            ).toEntity(),
        )
    }

    suspend fun delete(id: Long) {
        dao.delete(id)
    }

    suspend fun deleteAll() {
        dao.deleteAll()
    }
}
