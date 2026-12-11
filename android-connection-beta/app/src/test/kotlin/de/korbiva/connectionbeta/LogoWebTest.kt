package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Test
import java.net.InetAddress

class LogoWebTest {
    @Test fun publicAddressPolicyRejectsPrivateReservedAndTransitionNetworks() {
        for (ip in listOf("127.0.0.1","10.0.0.1","172.16.0.1","192.168.0.1","169.254.169.254","100.64.0.1","198.18.0.1","192.0.2.1","203.0.113.1","::1","fc00::1","fe80::1","2001:db8::1","2002::1","::ffff:127.0.0.1"))
            assertFalse(ip,LogoWeb.publicAddress(InetAddress.getByName(ip)))
        for (ip in listOf("8.8.8.8","1.1.1.1","192.0.78.1","2606:4700:4700::1111")) assertTrue(ip,LogoWeb.publicAddress(InetAddress.getByName(ip)))
    }
    @Test fun websiteRejectsCredentialsCleartextIpLiteralsPortsAndLocalNames() {
        for (uri in listOf("http://example.org","https://u:p@example.org","https://example.org:8443","https://localhost","https://127.0.0.1","https://[::1]","https://example.org/#secret"))
            assertThrows(uri,TestFailure::class.java) { LogoWeb.address(uri) }
        assertEquals("https://example.org/path",LogoWeb.address("https://example.org/path").toASCIIString())
        assertEquals("https://www.example.org",LogoWeb.address("www.example.org").toASCIIString())
        assertEquals("https://example.org",LogoWeb.address("example.org").toASCIIString())
    }
}
