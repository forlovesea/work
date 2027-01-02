package kr.chamber.monitor

import java.util.Base64
import okhttp3.OkHttpClient
import java.security.KeyStore
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager

internal data class Pairing(val host:String,val code:String,val cert:String,val login:String)

internal fun parsePair(text:String):Pairing {
    if(text.startsWith("CLMR1|")){
        require(text.length in 45..350)
        val p=text.split('|')
        require(p.size==4 && p[3] in listOf("operator","viewer2","viewer3","viewer4","viewer5","guest"))
        require(p[1].matches(Regex("[A-Za-z0-9.-]{1,253}(:[0-9]{1,5})?")))
        require(p[1].substringAfter(':',"443").toInt() in 1..65535)
        require(p[2].matches(Regex("[A-Za-z0-9_-]{32}")))
        return Pairing(p[1],p[2],"","")
    }
    require(text.length in 100..1800)
    val parts=text.split('|')
    require(parts.size==5 && ((parts[0]=="CLM7" && parts[4].matches(Regex("[A-Za-z0-9_.-]{1,32}"))) || (parts[0]=="CLM9" && parts[4]=="shared")))
    val ip=parts[1].split('.').map { it.toInt() }
    require(ip.size==4 && ip.joinToString(".")==parts[1] && ip.all{it in 0..255})
    require(ip[0]==10 || (ip[0]==192 && ip[1]==168) || (ip[0]==172 && ip[1] in 16..31))
    require(parts[2].matches(Regex("[a-zA-Z0-9_-]{32}")))
    require(parts[3].matches(Regex("[a-zA-Z0-9+/]+={0,2}")))
    privateClient(parts[3])
    return Pairing(parts[1]+":11443",parts[2],parts[3],if(parts[0]=="CLM9") "" else parts[4])
}

// Only this client trusts the scanned certificate. OkHttp still verifies the IP SAN.
internal fun privateClient(cert:String):OkHttpClient {
    if(cert.isEmpty()) return http
    val x=CertificateFactory.getInstance("X.509").generateCertificate(
        Base64.getDecoder().decode(cert).inputStream()) as X509Certificate
    x.checkValidity()
    val ks=KeyStore.getInstance(KeyStore.getDefaultType()).apply {
        load(null,null)
        setCertificateEntry("station",x)
    }
    val tm=TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply { init(ks) }
        .trustManagers.filterIsInstance<X509TrustManager>().single()
    val tls=SSLContext.getInstance("TLS").apply { init(null,arrayOf(tm),null) }
    return http.newBuilder().sslSocketFactory(tls.socketFactory,tm)
        .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false).connectTimeout(5,java.util.concurrent.TimeUnit.SECONDS).proxy(java.net.Proxy.NO_PROXY).connectionPool(okhttp3.ConnectionPool()).build()
}
