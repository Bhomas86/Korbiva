package de.korbiva.connectionbeta

import java.io.IOException
import java.time.Instant

enum class CacheAction(val label:String) { READ("Cache lesen"), WRITE("Cache speichern") }
data class CacheWarning(val action:CacheAction,val kind:IoKind,val at:String) {
    fun describe()="Lokaler Lesecache übersprungen: ${action.label} · ${kind.label} ($at). Bestätigte Serverdaten werden weiter geprüft."
}

/** Only a verified-resource cache may degrade. Sessions and Room are never wrapped. */
class ResilientResourceStore(private val delegate:ResourceStore):ResourceStore {
    @Volatile var warning:CacheWarning?=null;private set
    fun clearWarning() { warning=null }
    override fun get(key:String):String?=try {delegate.get(key)} catch(e:IOException) {
        warning=CacheWarning(CacheAction.READ,IoKind.of(e),Instant.now().toString());null
    }
    override fun put(key:String,raw:String) {
        try {delegate.put(key,raw)} catch(e:IOException) {
            warning=CacheWarning(CacheAction.WRITE,IoKind.of(e),Instant.now().toString())
        }
    }
}
internal fun ResourceStore.resilient():ResilientResourceStore = if(this is ResilientResourceStore) this else ResilientResourceStore(this)
