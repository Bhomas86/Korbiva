plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}
android {
    namespace = "de.korbiva.connectionbeta"
    compileSdk = 35
    defaultConfig {
        applicationId = "de.korbiva.app.connectiontest.beta"
        minSdk = 31
        targetSdk = 35
        versionCode = providers.environmentVariable("BETA_VERSION_CODE").orElse("1").get().toInt()
        versionName = "0.1.0-t15-beta"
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
    testImplementation("junit:junit:4.13.2")
}
