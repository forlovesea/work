package kr.chamber.monitor

import okhttp3.*
import okhttp3.RequestBody.Companion.toRequestBody
import org.junit.Test
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import java.io.File
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit

class LanTest {
    @Test fun diagnostics(){
        assertTrue(explain(HttpFailure(429)).contains("429"))
        assertTrue(explain(javax.net.ssl.SSLHandshakeException("")).contains("TLS"))
        assertTrue(explain(java.net.ConnectException()).contains("11443"))
    }

    @Test fun windowsGuest(){
        val root=File("../..").canonicalFile
        val python=File(root,".venv/Scripts/python.exe")
        assumeTrue(python.isFile)
        val script="""
from windows_client.local_tls import LocalTLS
from windows_client.station import Station
from windows_client.core import utc
import time
s=LocalTLS('127.0.0.1',0)
try:
 st=Station('127.0.0.1:'+str(s.port),s.token,s.context)
 st.worker.start()
 st.offer(['DRY','DRY'],dict(output='ON',watts=7.2,quality='VALID',meter_quality='VALID',meter_observed_at=utc(),last_watts=7.2),None)
 for _ in range(100):
  if s.backend.state.relay.online():break
  time.sleep(.05)
 print(s.port,flush=True)
 print(s.shared(True),flush=True)
 import sys
 sys.stdin.readline()
finally:
 st.stop.set()
 s.close()
"""
        val p=ProcessBuilder(python.path,"-c",script).directory(root).redirectError(ProcessBuilder.Redirect.INHERIT).start()
        try {
            val reader=p.inputStream.bufferedReader()
            val port=reader.readLine().toInt()
            val payload=reader.readLine()
            val pair=parsePair(payload.replace("|127.0.0.1|","|192.168.1.2|"))
            assertEquals("",pair.login)
            val client=privateClient(pair.cert)
            val base="https://127.0.0.1:$port/mobile/v1/"
            val grant=client.newCall(request(base+"enroll",pair.code).post(ByteArray(0).toRequestBody()).build()).execute().use {
                assertEquals(200,it.code)
                it.body!!.string()
            }
            val token=Regex("""access_token\x22:\x22([^\x22]+)""").find(grant)!!.groupValues[1]
            client.newCall(request(base+"state",token).build()).execute().use {
                assertEquals(200,it.code)
                assertTrue(it.body!!.string().contains("7.2"))
            }
            val q=LinkedBlockingQueue<String>()
            val socket=client.newWebSocket(request(base+"ws/state",token).build(),object:WebSocketListener(){
                override fun onMessage(ws:WebSocket,text:String){q.offer(text)}
                override fun onFailure(ws:WebSocket,t:Throwable,response:Response?){q.offer(explain(t))}
            })
            try { assertTrue(q.poll(8,TimeUnit.SECONDS)?.contains("7.2")==true) }
            finally {socket.cancel()}
        } finally {
            p.outputStream.close()
            if(!p.waitFor(5,TimeUnit.SECONDS)) p.destroyForcibly()
        }
    }
}
