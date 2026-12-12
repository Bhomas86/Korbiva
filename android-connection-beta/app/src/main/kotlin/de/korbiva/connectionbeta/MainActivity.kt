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
    LaunchedEffect(theme) { appearance.edit().putString("theme", theme).apply() }
    var confirmLogout by remember { mutableStateOf(false) }
    var shopping by rememberSaveable { mutableStateOf(true) }
    val dark = theme == "Dunkel" || theme == "System" && isSystemInDarkTheme()
    val colors = if (dark) darkColorScheme(primary = Color(0xFF8AD9B2), background = Color(0xFF14221C))
        else lightColorScheme(primary = Color(0xFF176343), background = Color(0xFFF7FAF5), secondaryContainer = Color(0xFFDFF1E5))
    val nativeProfile = model.session?.secret?.isNative == true
    BackHandler(enabled = nativeProfile && !shopping && !confirmLogout) { shopping = true }
    MaterialTheme(colorScheme = colors) {
        Surface(Modifier.fillMaxSize(), color = colors.background, contentColor = colors.onBackground) {
        if (shopping && model.session?.secret?.isNative == true) {
            NativeListScreen(model, dark) { shopping = false }
        } else if (shopping && model.session?.snapshot?.isModelOne == true) {
            ShoppingScreen(model, dark) { shopping = false }
        } else {
            Column(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing).imePadding()) {
                if (nativeProfile) {
                    NativePageHeader("Profil", subtitle = "Konto und App", back = { shopping = true })
                } else if (model.session == null && nativeLogin) {
                    NativePageHeader("Korbiva", subtitle = "Alles für deinen nächsten Einkauf")
                } else Surface(color = Color(0xFF145D43), contentColor = Color.White) {
                    Column(Modifier.fillMaxWidth().padding(20.dp)) {
                        Text("Korbiva", fontSize = 30.sp, fontWeight = FontWeight.Bold)
                        Text("Konto und Verbindung · ${BuildConfig.VERSION_NAME}")
                    }
                }
                Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(20.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                    val s = model.session
                    if (s == null) Text("Mit deiner Nextcloud verbinden", style = MaterialTheme.typography.headlineSmall)
                    if (s == null) {
                        if (!model.waiting) {
                            OutlinedTextField(server, { server = it }, label = { Text("Nextcloud-Adresse (HTTPS)") },
                                placeholder = { Text("https://cloud.beispiel.de") }, modifier = Modifier.fillMaxWidth(), singleLine = true,
                                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri), enabled = !model.busy)
                            if (!nativeLogin) OutlinedTextField(folder, { folder = it }, label = { Text("Gemeinsamer Ordner") },
                                supportingText = { Text("Name des Korbiva-Ordners. Die Einrichtung erfolgt nach der Anmeldung automatisch.") },
                                modifier = Modifier.fillMaxWidth(), singleLine = true, enabled = !model.busy)
                            Button(
                                { shopping = true; model.begin(server, folder, nativeLogin, openBrowser) },
                                Modifier.fillMaxWidth().heightIn(min = 56.dp),
                                enabled = !model.busy && server.isNotBlank() && (nativeLogin || folder.isNotBlank())
                            ) { Text("Mit Nextcloud anmelden") }
                            TextButton({ nativeLogin = !nativeLogin }, enabled = !model.busy) {
                                Text(if (nativeLogin) "Mit Syncordner anmelden" else "Mit nativer Korbiva-App anmelden")
                            }
                            Text("Die Anmeldung erfolgt im Browser. Diese App fragt kein Benutzerpasswort ab.")
                        } else {
                            Text("Anmeldung im Browser bestätigen, dann zu Korbiva zurückkehren.")
                            OutlinedButton({ model.refresh() }, enabled = !model.busy) { Text("Bestätigung erneut prüfen") }
                            TextButton({ model.cancelLogin() }) { Text("Anmeldung abbrechen") }
                        }
                    } else {
                        if (s.secret.isNative || s.snapshot?.isModelOne == true) Button({ shopping = true }, Modifier.fillMaxWidth()) { Text("Listen öffnen") }
                        if (s.secret.isNative) {
                            Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer)) {
                                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                    NativeSectionTitle("Nextcloud-Konto")
                                    Text(s.account.displayName, style = MaterialTheme.typography.titleLarge)
                                    if (s.account.uid != s.account.displayName) Text(s.account.uid)
                                    Text(s.secret.base, style = MaterialTheme.typography.bodySmall)
                                    Text(when {
                                        !model.online -> model.message
                                        model.nativePending -> "Warte auf Bestätigung"
                                        else -> "Synchronisiert"
                                    }, style = MaterialTheme.typography.labelLarge)
                                }
                            }
                        } else {
                            Text(s.account.displayName, style = MaterialTheme.typography.titleLarge)
                            Text("Konto: ${s.account.uid}")
                            Text("Server: ${s.secret.base}", style = MaterialTheme.typography.bodySmall)
                            Text("Syncordner: ${s.secret.folder}", style = MaterialTheme.typography.bodySmall)
                            Text("Gerätekennung zur Freischaltung: ${s.device}", style = MaterialTheme.typography.bodySmall)
                            if (s.snapshot?.deviceApproved(s.device, s.account.uid) != true) Text("Die Geräteanmeldung wird durch den Worker geprüft. Bis zur Bestätigung bleiben die Listen schreibgeschützt.")
                            val snap = s.snapshot
                            if (snap != null) {
                                Card {
                                    Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                        Text(if (model.online) "Bestätigter Serverstand" else "Gespeicherter Stand · möglicherweise veraltet", fontWeight = FontWeight.Bold)
                                        Text("Version ${snap.version}")
                                        Text("Letzte Prüfung: ${s.checked ?: "–"}", style = MaterialTheme.typography.bodySmall)
                                        if (snap.isModelOne) {
                                            Text("Dataset: ${snap.dataset}", style = MaterialTheme.typography.bodySmall)
                                            val d = snap.data
                                            Text("${d.getAsJsonArray("stores").size()} Geschäfte · ${d.getAsJsonArray("products").size()} Produkte")
                                            Text("${d.getAsJsonArray("entries").count { it.isJsonObject && it.asJsonObject.get("removed") == com.google.gson.JsonPrimitive(false) }} offene Posten")
                                            Text("Geschäfte: " + d.getAsJsonArray("stores").take(30).mapNotNull {
                                                it.takeIf { x -> x.isJsonObject }?.asJsonObject?.get("name")?.takeIf { x -> x.isJsonPrimitive && x.asJsonPrimitive.isString }?.asString
                                            }.joinToString(", "))
                                        } else Text("Legacy-Modell · keine fachliche Einkaufsansicht freigegeben")
                                        Text("Snapshot SHA-256 (zum Vergleich beider Handys):\n${snap.digest}", style = MaterialTheme.typography.bodySmall)
                                    }
                                }
                            }
                        }
                        Button({ model.refresh() }, Modifier.fillMaxWidth().heightIn(min = 56.dp), enabled = !model.busy) { Text("Verbindung erneut prüfen") }
                        OutlinedButton({ confirmLogout = true }, Modifier.fillMaxWidth().heightIn(min = 56.dp)) { Text("Dieses Gerät abmelden / Konto wechseln") }
                    }
                    if (model.session?.secret?.isNative == false) Card {
                        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("Wartung",fontWeight=FontWeight.Bold)
                            androidx.compose.foundation.text.selection.SelectionContainer {
                                Text(model.maintenance,style=MaterialTheme.typography.bodySmall)
                            }
                            TextButton({
                                val clipboard = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                                clipboard.setPrimaryClip(android.content.ClipData.newPlainText("Korbiva Workerstatus", model.maintenance))
                            }) { Text("Workerstatus kopieren") }
                            TextButton({ model.readMaintenance() },enabled=!model.maintenanceBusy) {
                                Text(if(model.maintenanceBusy) "Wird geladen …" else "Workerstatus abrufen")
                            }
                        }
                    }
                    model.enrollmentProgress?.let { progress ->
                        Text("Schritt ${progress.step}/4 · ${progress.text}")
                        progress.workerAt?.let { Text("Letzte Worker-Rückmeldung: $it",style=MaterialTheme.typography.bodySmall) }
                    }
                    if (!nativeProfile) {
                        if (model.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                        Text(model.message, color = MaterialTheme.colorScheme.onSurface, style = MaterialTheme.typography.bodyLarge)
                    }
                    Card {
                        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("Analyse und Synchronisierung", fontWeight = FontWeight.Bold)
                            if (nativeProfile) {
                                Column(Modifier.fillMaxWidth().height(104.dp).verticalScroll(rememberScrollState())) {
                                    androidx.compose.foundation.text.selection.SelectionContainer {
                                        Text(model.diagnostics, style = MaterialTheme.typography.bodySmall)
                                    }
                                }
                            } else androidx.compose.foundation.text.selection.SelectionContainer {
                                Text(model.diagnostics, style = MaterialTheme.typography.bodySmall)
                            }
                            TextButton({
                                val clipboard = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                                clipboard.setPrimaryClip(android.content.ClipData.newPlainText("Korbiva Diagnose", model.diagnostics))
                            }) { Text("Diagnose kopieren") }
                        }
                    }
                    HorizontalDivider()
                    BetaToolsProfile(model.session?.takeUnless { it.secret.isNative }, { model.stop() }, { model.start() })
                    Text("Darstellung", fontWeight = FontWeight.Bold)
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        for (choice in listOf("System", "Hell", "Dunkel")) FilterChip(selected = theme == choice, onClick = { theme = choice }, label = { Text(choice) })
                    }
                    Text("Automatisch nur im Vordergrund · Offline nur ansehen\nUnklare Aufträge bleiben bei Abmeldung getrennt vom lesenden Cache erhalten und werden bei erneuter Anmeldung mit demselben Konto geklärt.", style = MaterialTheme.typography.bodySmall)
                }
            }
        }
        if (confirmLogout) AlertDialog(onDismissRequest = { confirmLogout = false }, title = { Text("Nur dieses Gerät abmelden?") },
            text = { Text("Lokale Kontodaten und Cache werden entfernt. Gemeinsame Einkaufsdaten bleiben auf Nextcloud. Der eigene App-Token wird nach Möglichkeit widerrufen.") },
            confirmButton = { TextButton({ confirmLogout = false; server = ""; folder = ""; model.logout() }) { Text("Abmelden") } },
            dismissButton = { TextButton({ confirmLogout = false }) { Text("Abbrechen") } })
        }
    }
}
