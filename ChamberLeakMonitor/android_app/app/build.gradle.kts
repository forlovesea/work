plugins {
    id("com.android.application") version "8.10.1"
    id("org.jetbrains.kotlin.android") version "2.1.21"
    id("org.jetbrains.kotlin.plugin.compose") version "2.1.21"
}
android {
    namespace="kr.chamber.monitor"
    compileSdk=36
    defaultConfig {
        applicationId="kr.chamber.monitor"
        minSdk=35
        targetSdk=36
        versionCode=26
        versionName="v0.0.26"
    }
    buildFeatures { compose=true }
    flavorDimensions+="environment"
    productFlavors {
        create("live") { dimension="environment" }
        create("mock") { dimension="environment"; applicationIdSuffix=".mock" }
    }
    compileOptions {
        sourceCompatibility=JavaVersion.VERSION_17
        targetCompatibility=JavaVersion.VERSION_17
    }
}
kotlin { jvmToolchain(17) }
dependencies {
    implementation("com.google.firebase:firebase-messaging:24.1.2")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    testImplementation("junit:junit:4.13.2")
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation(platform("androidx.compose:compose-bom:2025.05.01"))
    implementation("androidx.compose.material3:material3")
}
