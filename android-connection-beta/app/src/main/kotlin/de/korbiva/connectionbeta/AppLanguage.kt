package de.korbiva.connectionbeta

import android.content.res.Configuration
import android.content.res.Resources
import androidx.annotation.StringRes
import androidx.compose.runtime.Composable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.runtime.remember
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import java.util.Locale

internal enum class AppLanguage(val setting: String, val nativeName: String) {
    SYSTEM("system", ""),
    ENGLISH("en", "English"),
    GERMAN("de", "Deutsch"),
    FRENCH("fr", "Français"),
    SPANISH("es", "Español"),
    DUTCH("nl", "Nederlands");

    fun resolve(systemLocales: Iterable<Locale>): Locale {
        if (this != SYSTEM) return Locale.forLanguageTag(setting)
        return systemLocales.firstOrNull { candidate -> entries.any { it.setting == candidate.language } }
            ?: Locale.ENGLISH
    }

    companion object {
        fun fromSetting(setting: String?) = entries.firstOrNull { it.setting == setting } ?: SYSTEM
    }
}

internal enum class DecimalSeparator(val symbol: Char) {
    COMMA(','), POINT('.');

    val example get() = format("0.5")
    fun format(quantity: String) = quantity.replace('.', symbol)

    companion object {
        fun fromSetting(setting: String?) = if (setting == ".") POINT else COMMA
    }
}

internal class AppStrings(private val resources: Resources, private val base: Resources = resources) {
    private val noticeIds by lazy { messageResources.associateBy { base.getString(it) } }
    val locale: Locale get() = resources.configuration.locales[0]
    fun text(@StringRes id: Int, vararg args: Any) =
        if (args.isEmpty()) resources.getString(id) else resources.getString(id, *args)
    // Worker and protocol errors also appear in the German support report.
    fun notice(message: String): String {
        if (locale.language == "de") return message
        val resource = noticeIds[message] ?: return message
        return text(resource)
    }

}

internal val LocalAppStrings = staticCompositionLocalOf<AppStrings?> { null }
internal val LocalDecimalSeparator = staticCompositionLocalOf { DecimalSeparator.COMMA }

@Composable
internal fun appStrings(): AppStrings {
    LocalAppStrings.current?.let { return it }
    val context = LocalContext.current
    val configuration = LocalConfiguration.current
    return remember(context, configuration) { AppStrings(context.resources) }
}

@Composable
internal fun appStrings(language: AppLanguage): AppStrings {
    val context = LocalContext.current
    val configuration = LocalConfiguration.current
    return remember(context, configuration, language) {
        val locales = configuration.locales
        val selected = language.resolve((0 until locales.size()).map { locales[it] })
        val localized = Configuration(configuration).apply { setLocale(selected) }
        val base = Configuration(configuration).apply { setLocale(Locale.GERMAN) }
        AppStrings(context.createConfigurationContext(localized).resources, context.createConfigurationContext(base).resources)
    }
}

private val messageResources = intArrayOf(
    R.string.fur_diesen_einkauf_gibt_es_keine_offenen_artikel,
    R.string.dieser_einkauf_kann_wegen_neuerer_einkaufe_nicht_wiederhergestell,
    R.string.der_einkaufswagen_ist_voll_bitte_schliesse_den_einkauf_ab,
    R.string.die_liste_ist_voll_der_artikel_bleibt_im_einkaufswagen,
    R.string.die_eingegebene_menge_passt_nicht_zur_offenen_menge_bitte_prufe_d,
    R.string.der_einkauf_wurde_inzwischen_geandert_die_aktion_wurde_nicht_uber,
    R.string.die_liste_ist_voll_der_artikel_wurde_nicht_gespeichert,
    R.string.fur_weitere_stammdaten_ist_kein_platz,
    R.string.dieser_eintrag_ist_bereits_vorhanden,
    R.string.die_menge_wurde_inzwischen_geandert_bitte_prufe_den_aktuellen_sta,
    R.string.geschaft_oder_einheit_ist_nicht_mehr_verfugbar,
    R.string.der_auftrag_passt_nicht_mehr_zum_aktuellen_stand_bitte_erneut_ein,
    R.string.die_anderung_konnte_auf_diesem_gerat_nicht_vorgemerkt_werden,
    R.string.bitte_deine_nextcloud_adresse_eingeben,
    R.string.bitte_die_anmeldung_im_browser_bestatigen_und_danach_zur_app_zuru,
    R.string.anmeldung_abgebrochen_eine_neue_anmeldung_kann_gestartet_werden,
    R.string.anmeldung_abgelaufen_bitte_neu_starten,
    R.string.warte_auf_die_bestatigung_falls_notig_die_app_im_browser_erneut_a,
    R.string.verbindung_bestatigt,
    R.string.anmeldung_ungultig_http_401_lokale_kontodaten_wurden_entfernt_bit,
    R.string.zugriff_verweigert_http_403_der_lokale_daten_cache_wurde_entfernt,
    R.string.die_native_einkaufsliste_ist_nicht_erreichbar_bitte_prufe_die_kor,
    R.string.die_native_einkaufsliste_ist_gerade_nicht_verfugbar_bitte_einrich,
    R.string.verbindung_zur_einkaufsliste_oder_lokaler_zugriff_fehlgeschlagen,
    R.string.verbindung_oder_geschutzte_speicherung_fehlgeschlagen_bestatigung,
    R.string.gespeicherter_stand_nur_ansehen,
    R.string.verbindung_zur_einkaufsliste_wird_gepruft,
    R.string.der_geschutzte_lokale_bestand_konnte_nicht_geoffnet_werden_bitte,
    R.string.die_kontoidentitat_hat_sich_geandert_lokale_daten_wurden_entfernt,
    R.string.lokales_abmelden_fehlgeschlagen_bitte_die_app_daten_uber_android,
    R.string.lokal_abgemeldet_serverwiderruf_noch_nicht_bestatigt_den_gerateto,
    R.string.dieses_gerat_ist_abgemeldet_sein_app_token_wurde_serverseitig_wid,
    R.string.lokal_abgemeldet_serverwiderruf_nicht_bestatigt_den_geratetoken_i,
    R.string.das_geschaft_wurde_inzwischen_geandert_bitte_offne_das_logo_erneu,
    R.string.die_menge_lasst_sich_in_den_ursprunglichen_einheiten_nicht_exakt,
    R.string.die_teilmenge_uberschreitet_die_offene_menge,
    R.string.bitte_eine_positive_menge_mit_hochstens_sechs_nachkommastellen_ei,
    R.string.die_menge_muss_grosser_als_null_sein_und_im_gultigen_bereich_lieg,
    R.string.die_folgeanderung_konnte_nicht_sicher_angewendet_werden_bitte_den,
    R.string.der_datenstand_wurde_zwischenzeitlich_geandert,
    R.string.in_diesem_geschaft_wurde_bereits_ein_neuer_einkauf_begonnen,
    R.string.seitdem_wurden_mindestens_drei_weitere_einkaufe_abgeschlossen,
    R.string.der_einkauf_ist_bereits_beendet,
    R.string.die_gerateberechtigung_fehlt,
    R.string.im_ziel_ist_der_artikel_bereits_vorhanden_bitte_das_zusammenlegen,
)
