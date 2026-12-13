package de.korbiva.connectionbeta

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

internal val NativeBadgeShape = RoundedCornerShape(12.dp)

@Composable
internal fun NativeHeaderBackground(home: Boolean = false, content: @Composable () -> Unit) {
    Box(Modifier.fillMaxWidth().clipToBounds().background(
        Brush.linearGradient(listOf(Color(0xFF006548), Color(0xFF08784D), Color(0xFF227749)))
    )) {
        Box(Modifier.matchParentSize()) {
            if (home) {
                Image(painterResource(R.drawable.home_foliage), null,
                    Modifier.align(Alignment.BottomEnd).width(160.dp).aspectRatio(176f / 108f), alpha = 0.65f)
            } else {
                Image(painterResource(R.drawable.page_leaf), null,
                    Modifier.align(Alignment.CenterEnd).padding(end = 16.dp).size(width = 30.dp, height = 46.dp),
                    alpha = 0.30f)
            }
        }
        content()
    }
}

@Composable
internal fun NativePageHeader(
    title: String,
    subtitle: String? = null,
    status: String? = null,
    back: (() -> Unit)? = null,
    badge: (@Composable () -> Unit)? = null,
    profile: (() -> Unit)? = null,
    initials: String = "",
) {
    val labels = appStrings()
    Surface(color = Color.Transparent, contentColor = Color.White) {
        NativeHeaderBackground {
            Column(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    if (back != null) IconButton(back, Modifier.semantics { contentDescription = labels.text(R.string.zuruck) }) {
                        Text("‹", style = MaterialTheme.typography.headlineMedium)
                    }
                    Column(Modifier.weight(1f)) {
                        subtitle?.takeIf { title != "Korbiva" }?.let {
                            Text(it, style = MaterialTheme.typography.labelLarge)
                        }
                        if (badge == null) {
                            Text(title, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                        } else badge()
                        subtitle?.takeIf { title == "Korbiva" }?.let {
                            Text(it, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                    if (profile != null) IconButton(profile, Modifier.semantics { contentDescription = labels.text(R.string.profil_offnen) }) {
                        Surface(color = Color(0xFFD8F4E4), contentColor = Color(0xFF155232), shape = CircleShape) {
                            Box(Modifier.size(40.dp), contentAlignment = Alignment.Center) {
                                Text(initials.ifBlank { "P" }, fontWeight = FontWeight.Bold)
                            }
                        }
                    }
                }
                status?.let {
                    Surface(color = Color.Black.copy(alpha = 0.22f), contentColor = Color.White, shape = CircleShape) {
                        Text(it, Modifier.padding(horizontal = 12.dp, vertical = 5.dp),
                            style = MaterialTheme.typography.labelMedium)
                    }
                }
            }
        }
    }
}

@Composable
internal fun NativeSectionTitle(title: String) {
    Text(title, Modifier.padding(bottom = 6.dp), style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Bold)
}

@Composable
internal fun NativeTextBadge(label: String, tint: Color) {
    Box(Modifier.size(48.dp).background(tint, NativeBadgeShape), contentAlignment = Alignment.Center) {
        Text(label, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
    }
}
