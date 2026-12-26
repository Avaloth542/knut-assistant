import java.net.URI
import java.security.MessageDigest

plugins { id("com.android.application") }

android {
    namespace = "app.knut"
    compileSdk = 37
    defaultConfig {
        applicationId = "app.knut"
        minSdk = 30
        targetSdk = 28 // not raised yet: everything was tested with it
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionName = rootProject.file("VERSION").readText().trim()
        ndk { abiFilters += listOf("arm64-v8a", "x86_64", "armeabi-v7a") }
    }
    signingConfigs {
        create("own") {
            storeFile = file(System.getenv("KNUT_KEYSTORE") ?: "none.p12")
            storeType = "PKCS12"
            storePassword = System.getenv("KNUT_KEYSTORE_PASSWORD")
            keyAlias = "knut"
            keyPassword = System.getenv("KNUT_KEYSTORE_PASSWORD")
        }
    }
    buildTypes { release { isMinifyEnabled = false; signingConfig = signingConfigs.getByName("own") } }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    androidResources { noCompress += listOf("tflite", "wasm", "fst", "mdl", "int", "conf", "dubm", "ie", "mat", "stats") }
    packaging { jniLibs.useLegacyPackaging = true }
    lint { abortOnError = true; disable += listOf("GradleDependency", "NewerVersionAvailable", "OldTargetApi", "ExpiredTargetSdkVersion", "AndroidGradlePluginVersion") }
}

dependencies {
    implementation("androidx.webkit:webkit:1.14.0")
    implementation("com.squareup.okhttp3:okhttp:5.5.1")
    implementation("net.java.dev.jna:jna:5.18.1@aar")
    implementation("org.tensorflow:tensorflow-lite:2.17.0")
    implementation("com.alphacephei:vosk-android:0.3.75@aar")
}

// The small offline models that listen on the phone itself: German for "Hey Knut", English for "stop".
fun speech(task: String, folder: String, name: String, sha: String) = tasks.register(task) {
    val out = file("src/main/assets/$folder")
    outputs.dir(out)
    inputs.property("model", name)
    doLast {
        val zip = File(temporaryDir, "model.zip")
        URI("https://alphacephei.com/vosk/models/$name.zip").toURL().openStream().use { i -> zip.outputStream().use { i.copyTo(it) } }
        val sum = MessageDigest.getInstance("SHA-256").digest(zip.readBytes()).joinToString("") { "%02x".format(it) }
        check(sum == sha) { "the speech model has changed: $sum" }
        project.copy { from(project.zipTree(zip)) { eachFile { path = path.substringAfter('/') }; includeEmptyDirs = false }; into(out) }
    }
}
val english = speech("modelEn", "model-en", "vosk-model-small-en-us-0.15", "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498")
val german = speech("modelDe", "model-de", "vosk-model-small-de-0.15", "b7e53c90b1f0a38456f4cd62b366ecd58803cd97cd42b06438e2c131713d5e43")
// The small model that finds people in a picture (EfficientDet-Lite0, Apache 2.0). It runs on the phone.
val person = tasks.register("modelPerson") {
    val out = file("src/main/assets/person.tflite")
    outputs.file(out)
    val sum = "2e04c53bfeac0ac2a30c057c7e2a777594ce39baaac35a92f74fb1e8c4fc4e0b"
    inputs.property("sum", sum)
    doLast {
        val b = URI("https://storage.googleapis.com/download.tensorflow.org/models/tflite/task_library/object_detection/android/lite-model_efficientdet_lite0_detection_metadata_1.tflite").toURL().readBytes()
        val is_ = MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02x".format(it) }
        check(is_ == sum) { "the model for people has changed: $is_ (${b.size} bytes)" }
        out.writeBytes(b)
    }
}
tasks.named("preBuild") { dependsOn(english, german, person) }
