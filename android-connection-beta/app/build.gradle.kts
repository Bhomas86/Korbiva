plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("org.jetbrains.kotlin.kapt")
}
val roomIntegrationTests = providers.gradleProperty("roomIntegrationTests").orElse("true").get().toBooleanStrict()
android {
    namespace = "de.korbiva.connectionbeta"
    compileSdk = 35
    defaultConfig {
        applicationId = "de.korbiva.app.ap11.dev"
        minSdk = 31
        targetSdk = 35
        versionCode = providers.environmentVariable("BETA_VERSION_CODE").orElse("1").get().toInt()
        versionName = "0.2.0-ap11-dev"
    }
    buildTypes {
        release {
            isDebuggable = false
            isMinifyEnabled = false
            // Testsignatur außerhalb des Repos. CI erzeugt eine eigene einmalige Betasignatur.
            signingConfig = signingConfigs.getByName("debug")
        }
    }
    buildFeatures { compose = true; buildConfig = true }
    testOptions {
        unitTests.isIncludeAndroidResources = true
        unitTests.all { it.testLogging.exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL }
    }
    sourceSets.getByName("test").resources.srcDir("../../contracts/sync-v1")
    sourceSets.getByName("test").resources.srcDir("schemas")
    if (roomIntegrationTests) sourceSets.getByName("test").java.srcDir("src/testRoom/kotlin")
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}
dependencies {
    implementation(platform("androidx.compose:compose-bom:2025.04.01"))
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation("androidx.compose.material3:material3")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.7.3")
    implementation("com.google.code.gson:gson:2.11.0")
    implementation("androidx.room:room-runtime:2.8.3")
    implementation("androidx.room:room-ktx:2.8.3")
    kapt("androidx.room:room-compiler:2.8.3")
    testImplementation("junit:junit:4.13.2")
    if (roomIntegrationTests) {
        testImplementation("org.robolectric:robolectric:4.14.1")
        testImplementation("androidx.test:core:1.6.1")
    }
}
kapt { arguments { arg("room.schemaLocation", "$projectDir/schemas") } }
