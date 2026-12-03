package com.tepmex.kpt.domain

enum class Step(val english: String, val russian: String) {
    A("Activating event", "Ситуация, возникновение желания"),
    B("Beliefs", "Автоматические мысли и убеждения"),
    C("Consequences", "Эмоциональная и поведенческая реакция"),
    D("Disputation", "Критическая проверка убеждения"),
    E("Effective new belief", "Альтернативное рациональное убеждение"),
    F("Follow-up", "Фактический результат и последующая оценка решения"),
}
