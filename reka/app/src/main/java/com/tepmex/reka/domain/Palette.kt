package com.tepmex.reka.domain

data class Tone(val ink: Long, val wash: Long)

object Palette {
    val tones = listOf(
        Tone(0xFF267663, 0xFFE6F4ED),
        Tone(0xFF436BB0, 0xFFEBF1FD),
        Tone(0xFFAA5943, 0xFFFCEEE9),
        Tone(0xFF996514, 0xFFFDF3DB),
        Tone(0xFF8154A1, 0xFFF4EDFA),
        Tone(0xFF527D35, 0xFFEEF5DF),
        Tone(0xFF397B90, 0xFFE6F3F7),
        Tone(0xFF966089, 0xFFFAEEF7),
    )
    val unbound = Tone(0xFF62706A, 0xFFF1F2EE)

    fun tone(index: Int): Tone = tones[Math.floorMod(index, tones.size)]
}
