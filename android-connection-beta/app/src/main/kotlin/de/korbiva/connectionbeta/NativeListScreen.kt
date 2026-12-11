package de.korbiva.connectionbeta

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp

@Composable
internal fun NativeListScreen(model: ConnectionModel, profile: () -> Unit) {
    var name by rememberSaveable { mutableStateOf("") }
    val focus = LocalFocusManager.current
    val enabled = model.online && !model.busy && !model.nativePending
    val canAdd = enabled && NextcloudListApi.validName(name.trim())
    val add = {
        if (canAdd && model.addNativeItem(name)) {
            name = ""
            focus.clearFocus()
        }
    }

    BackHandler(onBack = profile)
    Column(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing).imePadding()) {
        Surface(color = Color(0xFF145D43), contentColor = Color.White) {
            Row(Modifier.fillMaxWidth().padding(20.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                Column(Modifier.weight(1f)) {
                    Text("Allgemeine Liste", style = MaterialTheme.typography.headlineSmall)
                    Text(when {
                        !model.online -> model.message
                        model.nativePending -> "Warte auf Bestätigung"
                        else -> "Synchronisiert"
                    })
                }
                TextButton(profile, colors = ButtonDefaults.textButtonColors(contentColor = Color.White)) {
                    Text("Profil")
                }
            }
        }
        LazyColumn(
            Modifier.fillMaxSize(),
            contentPadding = PaddingValues(20.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            val list = model.nativeList
            if (list != null) {
                item {
                    OutlinedTextField(
                        name, { name = it }, Modifier.fillMaxWidth(), label = { Text("Artikel") },
                        enabled = model.online && !model.nativePending, singleLine = true,
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions(onDone = { add() })
                    )
                    Button(add, Modifier.fillMaxWidth(), enabled = canAdd) { Text("Hinzufügen") }
                    model.nativeNotice?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                }
                if (list.items.isEmpty()) {
                    item { Text("Die Liste ist leer.") }
                }
                items(list.items, key = { it.id }) { entry ->
                    Card(Modifier.fillMaxWidth()) { Text(entry.name, Modifier.padding(16.dp)) }
                }
            }
            if (!model.online) {
                item { TextButton({ model.refresh() }, enabled = !model.busy) { Text("Verbindung erneut prüfen") } }
            }
        }
    }
}
