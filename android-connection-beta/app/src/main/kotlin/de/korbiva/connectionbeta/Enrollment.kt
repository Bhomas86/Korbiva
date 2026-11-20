package de.korbiva.connectionbeta

import com.google.gson.JsonObject

/** Status helps the user; only the actual confirmed snapshot authorizes writes. */
data class EnrollmentProgress(val step: Int, val text: String, val workerAt: String? = null)

object Enrollment {
    fun request(device: String, mount: String): String {
        if (!device.matches(Regex("[0-9a-f]{32}"))) StrictJson.bad()
        return JsonObject().apply {
            addProperty("schema",1);addProperty("device_id",device);addProperty("request_id",device)
            addProperty("mount",Addresses.folder(mount))
        }.toString()
    }
    fun status(raw: String, device: String): EnrollmentProgress {
        val value=StrictJson.parse(raw,maxBytes=4096)
        if(value.keySet()!=setOf("schema","device_id","request_id","stage","updated_at","state_version") || value.number("schema")!=1L || value.text("device_id")!=device || value.text("request_id")!=device) StrictJson.bad()
        parseServerInstant(value.text("updated_at"))
        val step=when(value.text("stage")) {
            "checking" -> 2
            "provisioning", "waiting_worker" -> 3
            "ready" -> { if(value.get("state_version").isJsonNull || value.number("state_version")<0) StrictJson.bad();4 }
            else -> StrictJson.bad()
        }
        return EnrollmentProgress(step,when(step){2->"Zugang und Worker prüfen";3->"Ordner und Rechte einrichten";else->"Bestätigten Datenbestand laden"},value.text("updated_at"))
    }
}
