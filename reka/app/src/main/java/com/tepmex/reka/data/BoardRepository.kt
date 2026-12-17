package com.tepmex.reka.data

import com.tepmex.reka.domain.Board
import com.tepmex.reka.domain.BoardJson
import com.tepmex.reka.domain.DemoBoard
import com.tepmex.reka.domain.ImportOutcome
import java.io.File
import java.time.LocalDate
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

data class Mutation(val board: Board, val notice: String? = null)

class BoardRepository(
    private val file: File,
    private val today: () -> LocalDate = { LocalDate.now() },
) {
    private val mutex = Mutex()
    private val _board = MutableStateFlow(loadInitial())
    val board: StateFlow<Board> = _board.asStateFlow()

    suspend fun mutate(block: (Board) -> Mutation): Mutation = mutex.withLock {
        val mutation = block(_board.value)
        if (mutation.board != _board.value) {
            write(mutation.board)
            _board.value = mutation.board
        }
        mutation
    }

    private fun loadInitial(): Board {
        if (!file.exists()) {
            val demo = DemoBoard.create(today())
            write(demo)
            return demo
        }
        return when (val outcome = runCatching { BoardJson.import(file.readText()) }.getOrElse { ImportOutcome.Invalid }) {
            is ImportOutcome.Ok -> outcome.board
            else -> {
                val parent = file.parentFile
                if (parent != null) {
                    runCatching { file.copyTo(File(parent, "reka-board.bad.json"), overwrite = true) }
                }
                val demo = DemoBoard.create(today())
                write(demo)
                demo
            }
        }
    }

    private fun write(board: Board) {
        val parent = file.parentFile
        parent?.mkdirs()
        val tmp = if (parent != null) File(parent, "${file.name}.tmp") else File("${file.name}.tmp")
        tmp.writeText(BoardJson.encode(board))
        if (!tmp.renameTo(file)) {
            file.writeText(tmp.readText())
            tmp.delete()
        }
    }
}
