package de.korbiva.connectionbeta

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.ViewModelProvider
import androidx.core.net.toUri

class MainActivity : ComponentActivity() {
    private lateinit var model: ConnectionModel
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Screenshots for guided testing remain possible; hide the task preview on supported OSs.
        if (android.os.Build.VERSION.SDK_INT >= 33) setRecentsScreenshotEnabled(false)
        model = ViewModelProvider(this)[ConnectionModel::class.java]
        setContent { BetaApp(model) { address -> startActivity(Intent(Intent.ACTION_VIEW, address.toUri())) } }
    }
    override fun onStart() { super.onStart(); model.start() }
    override fun onStop() { model.stop(); super.onStop() }
}

@Composable private fun BetaApp(model: ConnectionModel, openBrowser: (String) -> Unit) {
    var server by rememberSaveable { mutableStateOf("") }
    var folder by rememberSaveable { mutableStateOf("") }
    var nativeLogin by rememberSaveable { mutableStateOf(true) }
    val context = LocalContext.current
    val appearance = remember { context.getSharedPreferences("appearance", android.content.Context.MODE_PRIVATE) }
    var theme by rememberSaveable { mutableStateOf(appearance.getString("theme", "System") ?: "System") }
    var languageSetting by rememberSaveable { mutableStateOf(appearance.getString("language", null)) }
    var decimalSetting by rememberSaveable { mutableStateOf(appearance.getString("decimalSeparator", null)) }
    val language = AppLanguage.fromSetting(languageSetting)
    val decimal = DecimalSeparator.fromSetting(decimalSetting)
    val labels = appStrings(language)
    LaunchedEffect(theme, languageSetting, decimalSetting) {
        appearance.edit().putString("theme", theme).putString("language", languageSetting)
            .putString("decimalSeparator", decimalSetting).apply()
    }
    var confirmLogout by remember { mutableStateOf(false) }
    var shopping by rememberSaveable { mutableStateOf(true) }
    val dark = theme == "Dunkel" || theme == "System" && isSystemInDarkTheme()
    val colors = if (dark) darkColorScheme(primary = Color(0xFF8AD9B2), background = Color(0xFF14221C))
        else lightColorScheme(primary = Color(0xFF176343), background = Color(0xFFF7FAF5), secondaryContainer = Color(0xFFDFF1E5))
    val nativeProfile = model.session?.secret?.isNative == true
    BackHandler(enabled = nativeProfile && !shopping && !confirmLogout) { shopping = true }
    CompositionLocalProvider(LocalAppStrings provides labels, LocalDecimalSeparator provides decimal) {
    MaterialTheme(colorScheme = colors) {
        Surface(Modifier.fillMaxSize(), color = colors.background, contentColor = colors.onBackground) {
        if (shopping && model.session?.secret?.isNative == true) {
            NativeListScreen(model, dark) { shopping = false }
        } else if (shopping && model.session?.snapshot?.isModelOne == true) {
            ShoppingScreen(model, dark) { shopping = false }
        } else {
            Column(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing).imePadding()) {
                if (nativeProfile) {
                    NativePageHeader(labels.text(R.string.profil), subtitle = labels.text(R.string.konto_und_app), back = { shopping = true })
                } else if (model.session == null && nativeLogin) {
                    NativePageHeader("Korbiva", subtitle = labels.text(R.string.alles_fur_deinen_nachsten_einkauf))
                } else Surface(color = Color(0xFF145D43), contentColor = Color.White) {
                    Column(Modifier.fillMaxWidth().padding(20.dp)) {
                        Text("Korbiva", fontSize = 30.sp, fontWeight = FontWeight.Bold)
                        Text(labels.text(R.string.konto_und_verbindung, BuildConfig.VERSION_NAME))
                    }
                }
                Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(20.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                    val s = model.session
                    if (s == null) Text(labels.text(R.string.mit_deiner_nextcloud_verbinden), style = MaterialTheme.typography.headlineSmall)
                    if (s == null) {
                        if (!model.waiting) {
                            OutlinedTextField(server, { server = it }, label = { Text(labels.text(R.string.nextcloud_adresse_https)) },
                                placeholder = { Text("https://cloud.beispiel.de") }, modifier = Modifier.fillMaxWidth(), singleLine = true,
                                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri), enabled = !model.busy)
                            if (!nativeLogin) OutlinedTextField(folder, { folder = it }, label = { Text(labels.text(R.string.gemeinsamer_ordner)) },
                                supportingText = { Text(labels.text(R.string.name_des_korbiva_ordners_die_einrichtung_erfolgt_nach_der_anmeldu)) },
                                modifier = Modifier.fillMaxWidth(), singleLine = true, enabled = !model.busy)
                            Button(
                                { shopping = true; model.begin(server, folder, nativeLogin, openBrowser) },
                                Modifier.fillMaxWidth().heightIn(min = 56.dp),
                                enabled = !model.busy && server.isNotBlank() && (nativeLogin || folder.isNotBlank())
                            ) { Text(labels.text(R.string.mit_nextcloud_anmelden)) }
                            TextButton({ nativeLogin = !nativeLogin }, enabled = !model.busy) {
                                Text(if (nativeLogin) labels.text(R.string.mit_syncordner_anmelden) else labels.text(R.string.mit_nativer_korbiva_app_anmelden))
                            }
                            Text(labels.text(R.string.die_anmeldung_erfolgt_im_browser_diese_app_fragt_kein_benutzerpas))
                        } else {
                            Text(labels.text(R.string.anmeldung_im_browser_bestatigen_dann_zu_korbiva_zuruckkehren))
                            OutlinedButton({ model.refresh() }, enabled = !model.busy) { Text(labels.text(R.string.bestatigung_erneut_prufen)) }
                            TextButton({ model.cancelLogin() }) { Text(labels.text(R.string.anmeldung_abbrechen)) }
                        }
                    } else {
                        if (s.secret.isNative || s.snapshot?.isModelOne == true) Button({ shopping = true }, Modifier.fillMaxWidth()) { Text(labels.text(R.string.listen_offnen)) }
                        if (s.secret.isNative) {
                            Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer)) {
                                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                    NativeSectionTitle(labels.text(R.string.nextcloud_konto))
                                    Text(s.account.displayName, style = MaterialTheme.typography.titleLarge)
                                    if (s.account.uid != s.account.displayName) Text(s.account.uid)
                                    Text(s.secret.base, style = MaterialTheme.typography.bodySmall)
                                    Text(when {
                                        !model.online -> labels.notice(model.message)
                                        model.nativePending -> labels.text(R.string.warte_auf_bestatigung)
                                        else -> labels.text(R.string.synchronisiert)
                                    }, style = MaterialTheme.typography.labelLarge)
                                }
                            }
                        } else {
                            Text(s.account.displayName, style = MaterialTheme.typography.titleLarge)
                            Text(labels.text(R.string.konto, s.account.uid))
                            Text(labels.text(R.string.server, s.secret.base), style = MaterialTheme.typography.bodySmall)
                            Text(labels.text(R.string.syncordner, s.secret.folder), style = MaterialTheme.typography.bodySmall)
                            Text(labels.text(R.string.geratekennung_zur_freischaltung, s.device), style = MaterialTheme.typography.bodySmall)
                            if (s.snapshot?.deviceApproved(s.device, s.account.uid) != true) Text(labels.text(R.string.die_gerateanmeldung_wird_durch_den_worker_gepruft_bis_zur_bestati))
                            val snap = s.snapshot
                            if (snap != null) {
                                Card {
                                    Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                        Text(if (model.online) labels.text(R.string.bestatigter_serverstand) else labels.text(R.string.gespeicherter_stand_moglicherweise_veraltet), fontWeight = FontWeight.Bold)
                                        Text(labels.text(R.string.version, snap.version))
                                        Text(labels.text(R.string.letzte_prufung, s.checked ?: "–"), style = MaterialTheme.typography.bodySmall)
                                        if (snap.isModelOne) {
                                            Text("Dataset: ${snap.dataset}", style = MaterialTheme.typography.bodySmall)
                                            val d = snap.data
                                            Text(labels.text(R.string.geschafte_produkte, d.getAsJsonArray("stores").size(), d.getAsJsonArray("products").size()))
                                            Text(labels.text(R.string.offene_posten, d.getAsJsonArray("entries").count { it.isJsonObject && it.asJsonObject.get("removed") == com.google.gson.JsonPrimitive(false) }))
                                            Text(labels.text(R.string.geschafte) + d.getAsJsonArray("stores").take(30).mapNotNull {
                                                it.takeIf { x -> x.isJsonObject }?.asJsonObject?.get("name")?.takeIf { x -> x.isJsonPrimitive && x.asJsonPrimitive.isString }?.asString
                                            }.joinToString(", "))
                                        } else Text(labels.text(R.string.legacy_modell_keine_fachliche_einkaufsansicht_freigegeben))
                                        Text(labels.text(R.string.snapshot_sha_256_zum_vergleich_beider_handys_n, snap.digest), style = MaterialTheme.typography.bodySmall)
                                    }
                                }
                            }
                        }
                        Button({ model.refresh() }, Modifier.fillMaxWidth().heightIn(min = 56.dp), enabled = !model.busy) { Text(labels.text(R.string.verbindung_erneut_prufen)) }
                        OutlinedButton({ confirmLogout = true }, Modifier.fillMaxWidth().heightIn(min = 56.dp)) { Text(labels.text(R.string.dieses_gerat_abmelden_konto_wechseln)) }
                    }
                    if (model.session?.secret?.isNative == false) Card {
                        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text(labels.text(R.string.wartung),fontWeight=FontWeight.Bold)
                            androidx.compose.foundation.text.selection.SelectionContainer {
                                Text(model.maintenance,style=MaterialTheme.typography.bodySmall)
                            }
                            TextButton({
                                val clipboard = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                                clipboard.setPrimaryClip(android.content.ClipData.newPlainText("Korbiva Workerstatus", model.maintenance))
                            }) { Text(labels.text(R.string.workerstatus_kopieren)) }
                            TextButton({ model.readMaintenance() },enabled=!model.maintenanceBusy) {
                                Text(if(model.maintenanceBusy) labels.text(R.string.wird_geladen) else labels.text(R.string.workerstatus_abrufen))
                            }
                        }
                    }
                    model.enrollmentProgress?.let { progress ->
                        Text(labels.text(R.string.schritt_4, progress.step, progress.text))
                        progress.workerAt?.let { Text(labels.text(R.string.letzte_worker_ruckmeldung, it),style=MaterialTheme.typography.bodySmall) }
                    }
                    if (!nativeProfile) {
                        if (model.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                        Text(labels.notice(model.message), color = MaterialTheme.colorScheme.onSurface, style = MaterialTheme.typography.bodyLarge)
                    }
                    Card {
                        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text(labels.text(R.string.analyse_und_synchronisierung), fontWeight = FontWeight.Bold)
                            if (nativeProfile) {
                                Column(Modifier.fillMaxWidth().height(104.dp).verticalScroll(rememberScrollState())) {
                                    androidx.compose.foundation.text.selection.SelectionContainer {
                                        Text(model.diagnostics(labels), style = MaterialTheme.typography.bodySmall)
                                    }
                                }
                            } else androidx.compose.foundation.text.selection.SelectionContainer {
                                Text(model.diagnostics(labels), style = MaterialTheme.typography.bodySmall)
                            }
                            TextButton({
                                val clipboard = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                                clipboard.setPrimaryClip(android.content.ClipData.newPlainText("Korbiva", model.diagnostics(labels)))
                            }) { Text(labels.text(R.string.diagnose_kopieren)) }
                        }
                    }
                    HorizontalDivider()
                    BetaToolsProfile(model.session?.takeUnless { it.secret.isNative }, { model.stop() }, { model.start() })
                    Text(labels.text(R.string.darstellung), fontWeight = FontWeight.Bold)
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        for ((choice, title) in listOf("System" to R.string.system, "Hell" to R.string.hell, "Dunkel" to R.string.dunkel)) {
                            FilterChip(selected = theme == choice, onClick = { theme = choice }, label = { Text(labels.text(title)) })
                        }
                    }
                    Choice(labels.text(R.string.sprache), language.setting, AppLanguage.entries.map {
                        it.setting to if (it == AppLanguage.SYSTEM) labels.text(R.string.systemsprache) else it.nativeName
                    }) { languageSetting = it }
                    Choice(labels.text(R.string.dezimalzeichen), decimal.symbol.toString(), DecimalSeparator.entries.map {
                        it.symbol.toString() to it.example
                    }) { decimalSetting = it }
                    Text(labels.text(R.string.automatisch_nur_im_vordergrund_offline_nur_ansehen_nunklare_auftr), style = MaterialTheme.typography.bodySmall)
                }
            }
        }
        if (confirmLogout) AlertDialog(onDismissRequest = { confirmLogout = false }, title = { Text(labels.text(R.string.nur_dieses_gerat_abmelden)) },
            text = { Text(labels.text(R.string.lokale_kontodaten_und_cache_werden_entfernt_gemeinsame_einkaufsda)) },
            confirmButton = { TextButton({ confirmLogout = false; server = ""; folder = ""; model.logout() }) { Text(labels.text(R.string.abmelden)) } },
            dismissButton = { TextButton({ confirmLogout = false }) { Text(labels.text(R.string.abbrechen)) } })
        }
    }
    }
}
