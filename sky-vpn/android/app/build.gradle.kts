plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.skyapps.vpn"
    compileSdk = 35

    buildFeatures { buildConfig = true }

    defaultConfig {
        val vpnApiBaseUrl = providers.gradleProperty("SKY_VPN_API_BASE_URL").orNull ?: ""
        buildConfigField("String", "SKY_VPN_API_BASE_URL", "\\"$vpnApiBaseUrl\\"")
        applicationId = "com.skyapps.vpn"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "0.2.0-test"
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
        isCoreLibraryDesugaringEnabled = true
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-ktx:1.10.0")
    implementation("androidx.appcompat:appcompat:1.7.0")

    // Official WireGuard Android userspace tunnel engine.
    implementation("com.wireguard.android:tunnel:1.0.20260102")
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.5")
}
