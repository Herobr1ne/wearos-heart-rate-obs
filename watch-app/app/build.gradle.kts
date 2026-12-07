plugins {
    id("com.android.application")
}

android {
    namespace = "de.hrbridge.watch"
    compileSdk = 36

    defaultConfig {
        applicationId = "de.hrbridge.watch"
        minSdk = 30          // Wear OS 3 (Galaxy Watch 4 and newer)
        targetSdk = 35       // on Wear OS 6, BODY_SENSORS is mapped to health.READ_HEART_RATE automatically
        versionCode = 4
        versionName = "1.3.1"

        // Default target PC; empty means "enter it in the app" (see gradle.properties)
        val host = (project.findProperty("pcHost") ?: "").toString().trim()
        val port = (project.findProperty("pcPort") ?: "5555").toString()
        buildConfigField("String", "PC_HOST", "\"$host\"")
        buildConfigField("int", "PC_PORT", port)
    }

    buildFeatures {
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
