package com.tepmex.reka.domain

import java.time.LocalDate
import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.put

sealed interface ImportOutcome {
    data class Ok(val board: Board) : ImportOutcome
    data class TooManyMains(val week: LocalDate) : ImportOutcome
    data object Invalid : ImportOutcome
}

@OptIn(ExperimentalSerializationApi::class)
object BoardJson {
    private val printer = Json {
        prettyPrint = true
        prettyPrintIndent = "  "
    }

    fun encode(board: Board): String {
        val root = buildJsonObject {
            put("v", buildJsonArray {
                board.values.forEach { value ->
                    add(buildJsonObject {
                        put("n", value.name)
                        put("k", value.icon)
                    })
                }
            })
            put("s", buildJsonArray {
                board.directions.forEach { direction ->
                    add(buildJsonObject {
                        put("n", direction.name)
                        put("k", direction.icon)
                        put("c", direction.color)
                    })
                }
            })
            put("a", buildJsonArray {
                board.activities.forEach { activity ->
                    add(buildJsonObject {
                        put("s", activity.direction)
                        put("n", activity.name)
                        put("t", activity.nextAction)
                        put("resume", activity.resume)
                        put("v", buildJsonArray { activity.values.forEach { add(JsonPrimitive(it)) } })
                    })
                }
            })
            put("r", buildJsonArray {
                board.entries.forEach { entry ->
                    add(buildJsonObject {
                        put("t", entry.text)
                        put("a", entry.activity)
                        put("p", entry.planWeek?.toString().orEmpty())
                        put("d", entry.doneOn?.toString().orEmpty())
                        put("main", entry.main && entry.planWeek != null)
                        put("emoji", entry.emoji)
                    })
                }
            })
            put("demo", board.demo)
        }
        return printer.encodeToString(kotlinx.serialization.json.JsonElement.serializer(), root)
    }

    fun import(text: String): ImportOutcome {
        if (text.length > 2_000_000) return ImportOutcome.Invalid
        val root = try {
            Json.parseToJsonElement(text).jsonObject
        } catch (_: Exception) {
            return ImportOutcome.Invalid
        }
        val values = root.objects("v") ?: return ImportOutcome.Invalid
        val directions = root.objects("s") ?: return ImportOutcome.Invalid
        val activities = root.objects("a") ?: return ImportOutcome.Invalid
        val entries = root.objects("r") ?: return ImportOutcome.Invalid
        if (values.isEmpty() || directions.isEmpty()) return ImportOutcome.Invalid
        val valueNodes = values.map { item ->
            ValueNode(
                name = item.string("n") ?: return ImportOutcome.Invalid,
                icon = item.string("k") ?: return ImportOutcome.Invalid,
            )
        }
        val directionNodes = directions.map { item ->
            DirectionNode(
                name = item.string("n") ?: return ImportOutcome.Invalid,
                icon = item.string("k") ?: return ImportOutcome.Invalid,
                color = item.intIn("c", 0, Palette.tones.lastIndex) ?: return ImportOutcome.Invalid,
            )
        }
        val cards = activities.map { item ->
            val links = item.array("v") ?: return ImportOutcome.Invalid
            ActivityCard(
                name = item.string("n") ?: return ImportOutcome.Invalid,
                direction = item.intIn("s", 0, directionNodes.lastIndex) ?: return ImportOutcome.Invalid,
                nextAction = item.string("t") ?: return ImportOutcome.Invalid,
                resume = item.optionalString("resume"),
                values = links.map { link ->
                    link.whole()?.takeIf { it in valueNodes.indices } ?: return ImportOutcome.Invalid
                }.distinct(),
            )
        }
        val mains = mutableMapOf<LocalDate, Int>()
        val rows = entries.map { item ->
            val textValue = item.string("t") ?: return ImportOutcome.Invalid
            val activity = item.whole("a") ?: return ImportOutcome.Invalid
            if (activity != -1 && activity !in cards.indices) return ImportOutcome.Invalid
            val planField = item.date("p")
            val doneField = item.date("d")
            if (planField is DateField.Missing || doneField is DateField.Missing) return ImportOutcome.Invalid
            val planRaw = (planField as? DateField.Day)?.date
            val doneRaw = (doneField as? DateField.Day)?.date
            if (planRaw == null && doneRaw == null) return ImportOutcome.Invalid
            val plan = planRaw?.let(WeekMath::monday)
            val main = plan != null && item.boolTrue("main")
            if (main) {
                val week = plan ?: return ImportOutcome.Invalid
                val count = (mains[week] ?: 0) + 1
                if (count > MAIN_TASK_CAP) return ImportOutcome.TooManyMains(week)
                mains[week] = count
            }
            JournalEntry(
                text = textValue,
                activity = activity,
                planWeek = plan,
                doneOn = doneRaw,
                main = main,
                emoji = item.optionalString("emoji"),
            )
        }
        val demo = (root["demo"] as? JsonPrimitive)?.booleanOrNull == true
        return ImportOutcome.Ok(
            Board(
                values = valueNodes,
                directions = directionNodes,
                activities = cards,
                entries = rows,
                demo = demo,
            ),
        )
    }

    private fun JsonObject.objects(key: String): List<JsonObject>? {
        val array = this[key] as? JsonArray ?: return null
        return array.map { it as? JsonObject ?: return null }
    }

    private fun JsonObject.array(key: String): List<kotlinx.serialization.json.JsonElement>? =
        (this[key] as? JsonArray)?.toList()

    private fun JsonObject.string(key: String): String? =
        (this[key] as? JsonPrimitive)?.contentOrNull?.takeIf { (this[key] as JsonPrimitive).isString }

    private fun JsonObject.optionalString(key: String): String {
        val primitive = this[key] as? JsonPrimitive ?: return ""
        return if (primitive.isString) primitive.content else ""
    }

    private fun JsonObject.intIn(key: String, min: Int, max: Int): Int? =
        whole(key)?.takeIf { it in min..max }

    private fun JsonObject.whole(key: String): Int? = (this[key] as? JsonPrimitive)?.whole()

    private fun kotlinx.serialization.json.JsonElement.whole(): Int? {
        val primitive = this as? JsonPrimitive ?: return null
        if (primitive.isString) return null
        val text = primitive.content
        val value = text.toIntOrNull() ?: return null
        if (value.toString() != text) return null
        return value
    }

    private fun JsonObject.date(key: String): DateField {
        val primitive = this[key] as? JsonPrimitive ?: return DateField.Missing
        if (!primitive.isString) return DateField.Missing
        if (primitive.content.isEmpty()) return DateField.Empty
        if (!DATE.matches(primitive.content)) return DateField.Missing
        val parsed = try {
            LocalDate.parse(primitive.content)
        } catch (_: Exception) {
            return DateField.Missing
        }
        if (parsed.toString() != primitive.content) return DateField.Missing
        return DateField.Day(parsed)
    }

    private fun JsonObject.boolTrue(key: String): Boolean =
        (this[key] as? JsonPrimitive)?.booleanOrNull == true

    private val DATE = Regex("""\d{4}-\d{2}-\d{2}""")
}

private sealed interface DateField {
    data object Missing : DateField
    data object Empty : DateField
    data class Day(val date: LocalDate) : DateField
}
