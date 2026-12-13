package de.korbiva.connectionbeta

import androidx.annotation.DrawableRes
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp

internal val NativeListCardShape = RoundedCornerShape(18.dp)
private val checkoutInk = Color(0xFF693208)

internal data class HomeStoreColors(val row: Color, val badge: Color, val ink: Color, val action: Color)

internal fun homeStoreColors(dark: Boolean, index: Int): HomeStoreColors =
    (if (dark) darkStoreColors else lightStoreColors)[index % lightStoreColors.size]

private fun generalListColor(dark: Boolean) = if (dark) Color(0xFF264D3A) else Color(0xFFC9F2DC)
private fun generalListInk(dark: Boolean) = if (dark) Color(0xFFD8F6E2) else Color(0xFF133C27)

@Composable
internal fun nativeArticleCardColors(dark: Boolean, list: NativeList, storeId: String?): CardColors {
    val storeIndex = list.stores.indexOfFirst { it.id == storeId }
    val store = if (storeIndex >= 0) homeStoreColors(dark, storeIndex) else null
    val background = store?.row ?: generalListColor(dark)
    val ink = store?.ink ?: generalListInk(dark)
    return CardDefaults.cardColors(containerColor = background, contentColor = ink,
        disabledContainerColor = background, disabledContentColor = ink.copy(alpha = 0.65f))
}

private val lightStoreColors = listOf(
    HomeStoreColors(Color(0xFFE2F3E9), Color(0xFFC1E9B1), Color(0xFF135834), Color(0xFF076C3F)),
    HomeStoreColors(Color(0xFFFFECE0), Color(0xFFFFD1AD), Color(0xFF9B361F), Color(0xFFAC3923)),
    HomeStoreColors(Color(0xFFF0E8F8), Color(0xFFDFCCF7), Color(0xFF56318D), Color(0xFF653585)),
)

private val darkStoreColors = listOf(
    HomeStoreColors(Color(0xFF203D30), Color(0xFF2C593E), Color(0xFFC7F0D3), Color(0xFF076C3F)),
    HomeStoreColors(Color(0xFF463027), Color(0xFF714331), Color(0xFFFFD8C0), Color(0xFFAC3923)),
    HomeStoreColors(Color(0xFF392D47), Color(0xFF58426F), Color(0xFFEAD8FF), Color(0xFF653585)),
)

@Composable
internal fun NativeHomeHeader(status: String, statusTint: Color, initials: String, profile: () -> Unit) {
    val labels = appStrings()
    NativeHeaderBackground(home = true) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Image(painterResource(R.drawable.home_basket), null, Modifier.size(50.dp))
                Column(Modifier.weight(1f)) {
                    Text("Korbiva", color = Color.White, style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
                    Text(labels.text(R.string.alles_fur_deinen_nachsten_einkauf), color = Color.White, style = MaterialTheme.typography.bodyMedium)
                }
                IconButton(profile, Modifier.semantics { contentDescription = labels.text(R.string.profil_offnen) }) {
                    Surface(color = Color(0xFF07594C), contentColor = Color.White, shape = CircleShape,
                        border = androidx.compose.foundation.BorderStroke(2.dp, Color(0xFFE6FFF0))) {
                        Box(Modifier.size(42.dp), contentAlignment = Alignment.Center) {
                            Text(initials.ifBlank { "P" }, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                        }
                    }
                }
            }
            Surface(color = Color(0xFF00583E), contentColor = Color.White, shape = CircleShape,
                border = androidx.compose.foundation.BorderStroke(1.dp, Color(0xFFE6FFF0))) {
                Row(Modifier.padding(horizontal = 10.dp, vertical = 5.dp), verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(7.dp)) {
                    Box(Modifier.size(9.dp).background(statusTint, CircleShape))
                    Text(status, style = MaterialTheme.typography.labelLarge)
                }
            }
        }
    }
}

@Composable
internal fun HomeSection(title: String) {
    Text(title.uppercase(appStrings().locale), Modifier.padding(start = 4.dp, bottom = 5.dp),
        style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, fontWeight = FontWeight.Bold)
}

@Composable
internal fun HomeActiveShopping(name: String, resume: () -> Unit) {
    val labels = appStrings()
    val title = labels.text(R.string.gemeinsamer_einkauf_lauft).uppercase(labels.locale)
    val context = labels.text(R.string.einkauf_fortsetzen)
    val action = labels.text(R.string.fortsetzen_aktion)
    val fontScale = LocalDensity.current.fontScale
    Surface(color = Color(0xFFFFE7AA), contentColor = checkoutInk, shape = NativeListCardShape) {
        BoxWithConstraints(Modifier.fillMaxWidth().padding(12.dp)) {
            val stacked = maxWidth < 270.dp || fontScale >= 1.3f
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Surface(color = Color(0xFFFFD087), contentColor = checkoutInk, shape = CircleShape) {
                    Row(Modifier.padding(horizontal = 9.dp, vertical = 4.dp), verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        HomeGlyph(R.drawable.home_people, checkoutInk, Modifier.size(17.dp))
                        Text(title, style = MaterialTheme.typography.labelSmall, fontWeight = FontWeight.Bold)
                    }
                }
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    HomeGlyph(R.drawable.korbiva_cart, checkoutInk, Modifier.size(29.dp))
                    Column(Modifier.weight(1f)) {
                        Text(name, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                        Text(context, style = MaterialTheme.typography.bodySmall)
                    }
                    if (!stacked) HomeResumeButton(action, resume)
                }
                if (stacked) HomeResumeButton(action, resume, Modifier.fillMaxWidth())
            }
        }
    }
}

@Composable
private fun HomeResumeButton(action: String, resume: () -> Unit, modifier: Modifier = Modifier) {
    Button(resume, modifier.heightIn(min = 48.dp), shape = RoundedCornerShape(13.dp),
        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFAA390A), contentColor = Color.White),
        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp)) {
        Text(action, fontWeight = FontWeight.Bold)
        HomeGlyph(R.drawable.home_chevron, Color.White, Modifier.size(17.dp))
    }
}

@Composable
internal fun HomeGeneralList(name: String, count: String, dark: Boolean, open: () -> Unit) {
    val ink = generalListInk(dark)
    Surface(onClick = open, color = generalListColor(dark), contentColor = ink, shape = NativeListCardShape) {
        HomeListRow(name, count, { Image(painterResource(R.drawable.home_checklist), null, Modifier.size(49.dp)) },
            Modifier.fillMaxWidth().heightIn(min = 62.dp).padding(horizontal = 10.dp, vertical = 8.dp), ink)
    }
}

@Composable
internal fun HomeStoreRow(
    name: String, count: String, colors: HomeStoreColors, cartEnabled: Boolean,
    cartDescription: String?, badge: @Composable () -> Unit, openList: () -> Unit, startShopping: () -> Unit,
) {
    Surface(Modifier.fillMaxWidth(), color = colors.row, contentColor = colors.ink, shape = NativeListCardShape) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            HomeListRow(name, count, badge,
                Modifier.weight(1f).clickable(role = Role.Button, onClick = openList)
                    .heightIn(min = 62.dp).padding(horizontal = 10.dp, vertical = 7.dp), colors.ink)
            if (cartDescription != null) {
                FilledIconButton(
                    onClick = startShopping, enabled = cartEnabled, shape = RoundedCornerShape(15.dp),
                    modifier = Modifier.padding(end = 8.dp).size(width = 54.dp, height = 48.dp)
                        .semantics { contentDescription = cartDescription },
                    colors = IconButtonDefaults.filledIconButtonColors(containerColor = colors.action, contentColor = Color.White),
                ) {
                    Icon(painterResource(R.drawable.korbiva_cart), null, Modifier.size(27.dp))
                }
            }
        }
    }
}

@Composable
private fun HomeListRow(name: String, count: String, badge: @Composable () -> Unit, modifier: Modifier, ink: Color) {
    Row(modifier, verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        badge()
        Column(Modifier.weight(1f)) {
            Text(name, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
            Text(count, style = MaterialTheme.typography.bodyMedium)
        }
        HomeGlyph(R.drawable.home_chevron, ink, Modifier.size(21.dp))
    }
}

@Composable
internal fun HomeAddStore(label: String, enabled: Boolean, dark: Boolean, add: () -> Unit) {
    val ink = if (dark) Color(0xFFD8F6E2) else Color(0xFF145432)
    FilledTonalButton(
        add, Modifier.fillMaxWidth().heightIn(min = 48.dp), enabled = enabled, shape = NativeListCardShape,
        colors = ButtonDefaults.filledTonalButtonColors(
            containerColor = if (dark) Color(0xFF264D3A) else Color(0xFFDDF5E8), contentColor = ink,
        )
    ) {
        HomeGlyph(R.drawable.home_add, LocalContentColor.current, Modifier.size(20.dp))
        Spacer(Modifier.width(8.dp))
        Text(label, fontWeight = FontWeight.Bold)
    }
}

@Composable
internal fun HomeNavigation(page: String, dark: Boolean, navigate: (String) -> Unit) {
    val labels = appStrings()
    val tabs = listOf(
        Triple("lists", R.string.listen, R.drawable.home_list),
        Triple("shops", R.string.einkaufen, R.drawable.korbiva_cart),
        Triple("archive", R.string.verlauf, R.drawable.home_history),
    )
    Surface(tonalElevation = 2.dp, shadowElevation = 3.dp, color = MaterialTheme.colorScheme.surface) {
        Row(Modifier.fillMaxWidth().selectableGroup().padding(horizontal = 10.dp, vertical = 5.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
            for ((target, title, icon) in tabs) {
                val selected = page == target
                val highlight = if (dark) Color(0xFF2A533D) else Color(0xFFC9F2DC)
                val ink = if (selected && !dark) Color(0xFF135534) else MaterialTheme.colorScheme.onSurface
                Column(
                    Modifier.weight(1f).clip(NativeListCardShape).background(if (selected) highlight else Color.Transparent)
                        .selectable(selected, role = Role.Tab, onClick = { navigate(target) })
                        .heightIn(min = 54.dp).padding(horizontal = 3.dp, vertical = 5.dp),
                    horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center
                ) {
                    HomeGlyph(icon, ink, Modifier.size(23.dp))
                    Text(labels.text(title), style = MaterialTheme.typography.labelMedium, color = ink, textAlign = TextAlign.Center,
                        fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium)
                }
            }
        }
    }
}

@Composable
private fun HomeGlyph(@DrawableRes drawable: Int, ink: Color, modifier: Modifier) {
    Icon(painterResource(drawable), null, modifier, tint = ink)
}
