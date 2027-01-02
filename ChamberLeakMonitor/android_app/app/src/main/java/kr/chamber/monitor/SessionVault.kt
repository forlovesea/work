package kr.chamber.monitor

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

internal class SessionVault(context: Context) {
    private val prefs = context.getSharedPreferences("relay", Context.MODE_PRIVATE)
    private val alias = "chamber.mobile.session"
    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        return store.getKey(alias,null) as? SecretKey ?: KeyGenerator.getInstance(
            KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore").apply {
                init(KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
            }.generateKey()
    }

    fun save(base:String, refresh:String, cert:String, monitor:String="", since:Long=0, push:String="") {
        val cipher=Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE,key())
        require(cipher.iv.size==12)
        val data=cipher.iv+cipher.doFinal("$base\n$refresh\n$cert\n$monitor\n$since\n$push".toByteArray())
        check(prefs.edit().putString("session",Base64.encodeToString(data,Base64.NO_WRAP)).commit())
    }

    fun read()=registration()?.let { Triple(it[0],it[1],it.getOrElse(2){""}) }
    fun registration():List<String>? {
        val value=prefs.getString("session",null) ?: return null
        return runCatching {
            val data=Base64.decode(value,Base64.NO_WRAP)
            val cipher=Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE,key(),GCMParameterSpec(128,data,0,12))
            val fields=cipher.doFinal(data,12,data.size-12).decodeToString().split('\n')
            val (base,token)=fields
            require(base.startsWith("https://") && token.isNotBlank())
            fields
        }.getOrNull()
    }

    fun clear() { prefs.edit().clear().commit() }
}
