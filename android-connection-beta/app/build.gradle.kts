import java.util.Properties
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("org.jetbrains.kotlin.kapt")
}
val roomIntegrationTests = providers.gradleProperty("roomIntegrationTests").orElse("true").get().toBooleanStrict()
val robolectricRepository = providers.gradleProperty("robolectricRepository").orNull
val releaseMetadata = Properties().apply { rootProject.file("release.properties").inputStream().use { load(it) } }
val distribution = providers.gradleProperty("distribution").orElse("review").get()
require(distribution in setOf("review", "release")) { "Unknown distribution" }
val signedRelease = distribution == "release"
val betaVersion = releaseMetadata.getProperty("versionName").contains("-beta.")
val betaTools = providers.gradleProperty("betaTools")
    .orElse(releaseMetadata.getProperty("betaTools", betaVersion.toString())).get().toBooleanStrict()
require(!betaTools || betaVersion) { "Beta tools cannot be included in a stable version" }
fun signingValue(key: String): String = providers.environmentVariable(key).orNull?.takeIf { it.isNotBlank() }
    ?: error("Missing protected signing configuration: $key")
android {
    namespace = "de.korbiva.connectionbeta"
    compileSdk = 35
    // The profile can select any supported language even after an offline install.
    bundle {
        language { enableSplit = false }
    }
    defaultConfig {
        applicationId = if (signedRelease) "de.korbiva.app" else "de.korbiva.app.review"
        minSdk = 31
        targetSdk = 35
        versionCode = releaseMetadata.getProperty("versionCode").toInt()
        versionName = releaseMetadata.getProperty("versionName") + if (signedRelease) "" else "-review"
    }
    signingConfigs {
        if (signedRelease) create("permanent") {
            storeFile = file(signingValue("ANDROID_SIGNING_STORE_FILE"))
            storePassword = signingValue("ANDROID_SIGNING_STORE_PASSWORD")
            keyAlias = signingValue("ANDROID_SIGNING_KEY_ALIAS")
            keyPassword = signingValue("ANDROID_SIGNING_KEY_PASSWORD")
        }
    }
    buildTypes {
        release {
            isDebuggable = false
            isMinifyEnabled = false
            // Only the explicitly selected release distribution can use the permanent key.
            signingConfig = signingConfigs.getByName(if (signedRelease) "permanent" else "debug")
        }
    }
    buildFeatures { compose = true; buildConfig = true }
    testOptions {
        unitTests.isIncludeAndroidResources = true
        unitTests.all { test ->
            test.testLogging.exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
            // Robolectric resolves Android runtimes separately from Gradle's test classpath.
            if (robolectricRepository != null) {
                test.systemProperty("robolectric.dependency.repo.url", robolectricRepository)
            }
        }
    }
    sourceSets.getByName("main").java.srcDir(if (betaTools) "src/betaTools/kotlin" else "src/stableTools/kotlin")
    if (betaTools) sourceSets.getByName("test").java.srcDir("src/testBeta/kotlin")
    sourceSets.getByName("test").resources.srcDir("../../contracts/sync-v1")
    sourceSets.getByName("test").resources.srcDir("../../contracts/sync-v2")
    sourceSets.getByName("test").resources.srcDir("schemas")
    if (roomIntegrationTests) sourceSets.getByName("test").java.srcDir("src/testRoom/kotlin")
    if (roomIntegrationTests && betaTools) sourceSets.getByName("test").java.srcDir("src/testBetaRoom/kotlin")
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
dependencies {
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation(platform("androidx.compose:compose-bom:2025.04.01"))
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation("androidx.compose.material3:material3")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.7.3")
    implementation("com.google.code.gson:gson:2.11.0")
    implementation("androidx.room:room-runtime:2.8.3")
    implementation("androidx.room:room-ktx:2.8.3")
    kapt("androidx.room:room-compiler:2.8.3")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.8.1")
    if (roomIntegrationTests) {
        testImplementation("org.robolectric:robolectric:4.14.1")
        testImplementation("androidx.test:core:1.6.1")
        testImplementation("androidx.compose.ui:ui-test-junit4")
    }
}
kapt { arguments { arg("room.schemaLocation", "$projectDir/schemas") } }
