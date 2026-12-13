pluginManagement {
    repositories { google(); mavenCentral(); gradlePluginPortal() }
}
val robolectricRepository = providers.gradleProperty("robolectricRepository").orNull
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
        if (robolectricRepository != null) {
            // Gradle cannot fall back to another repository after an artifact download returns HTTP 429.
            exclusiveContent {
                forRepository { maven(robolectricRepository) }
                filter { includeGroup("org.robolectric") }
            }
        }
    }
}
rootProject.name = "KorbivaConnectionBeta"
include(":app")
