package com.tepmex.reka.domain

import java.time.LocalDate

object DemoBoard {
    fun create(today: LocalDate): Board {
        val week = WeekMath.monday(today)
        val yesterday = today.minusDays(1)
        val recent = if (yesterday.isBefore(week)) today else yesterday
        val values = listOf(
            ValueNode("Свобода", "compass"),
            ValueNode("Безопасность", "shield"),
            ValueNode("Близость", "heart"),
            ValueNode("Удовольствие", "sun"),
            ValueNode("Любознательность", "spark"),
            ValueNode("Здоровье", "leaf"),
        )
        val directions = listOf(
            DirectionNode("Китайский", "book", 0),
            DirectionNode("Работа", "work", 1),
            DirectionNode("Свои проекты", "code", 4),
            DirectionNode("Семья", "people", 2),
            DirectionNode("Дом и финансы", "home", 6),
            DirectionNode("Отдых", "sun", 3),
            DirectionNode("Движение", "wave", 5),
        )
        val activities = listOf(
            ActivityCard("Anki", 0, "Повторить одну карточку", "", listOf(4)),
            ActivityCard("Reverend Insanity", 0, "Прочитать один абзац с пиньинем", "Глава 1, абзац 4. Проверить чтение 行 в контексте.", listOf(3, 4)),
            ActivityCard("HSK", 0, "Прослушать один диалог без текста", "", listOf(0, 4)),
            ActivityCard("Новая команда", 1, "Написать коллеге и уточнить первую задачу", "", listOf(1, 2)),
            ActivityCard("BRY School", 1, "Открыть пример запроса к API САЛИД", "Открыл документацию, нашёл раздел об авторизации.", listOf(0, 1)),
            ActivityCard("HanziGarden", 2, "Набросать один экран карты иероглифов", "", listOf(0, 4)),
            ActivityCard("Babel", 2, "Записать один вопрос к следующему эксперименту", "", listOf(4)),
            ActivityCard("INBOX", 2, "Посмотреть последнюю идею для приложения", "", listOf(0)),
            ActivityCard("Время вдвоём", 3, "Предложить прогулку после ужина", "", listOf(2, 3)),
            ActivityCard("Родные", 3, "Отправить короткое голосовое сообщение", "", listOf(2)),
            ActivityCard("Квартира", 4, "Проверить, готов ли отчёт об оценке", "", listOf(1)),
            ActivityCard("Бюджет", 4, "Посмотреть ближайший обязательный платёж", "", listOf(0, 1)),
            ActivityCard("Анафем", 5, "Открыть книгу на закладке", "Дочитал до середины книги. Закладка на следующей главе.", listOf(3, 4)),
            ActivityCard("Игры", 5, "Загрузить последнее сохранение", "", listOf(3)),
            ActivityCard("Бассейн", 6, "Положить плавки в рюкзак", "", listOf(5, 3)),
            ActivityCard("Прогулки", 6, "Выйти с собакой по любимому маршруту", "", listOf(5)),
        )
        val texts = listOf(
            "Отправить отчёт об оценке в банк" to 10,
            "Разобрать авторизацию САЛИД" to 4,
            "Познакомиться с новой командой" to 3,
            "Сходить в бассейн" to 14,
            "Нашёл способ добавить пиньинь в EPUB" to 1,
            "Погуляли вдвоём после ужина" to 8,
            "Прочитал ещё одну главу «Анафема»" to 12,
        )
        val emoji = listOf("📄", "💻", "👋", "🏊", "📖", "🌿", "📚")
        val entries = texts.mapIndexed { index, (text, activity) ->
            val planned = index <= 3
            val done = when (index) {
                2 -> recent
                4, 6 -> today
                5 -> recent
                else -> null
            }
            JournalEntry(
                text = text,
                activity = activity,
                planWeek = if (planned) week else null,
                doneOn = done,
                main = index == 0 || index == 2,
                emoji = emoji[index],
            )
        }
        return Board(values, directions, activities, entries, demo = true)
    }
}
