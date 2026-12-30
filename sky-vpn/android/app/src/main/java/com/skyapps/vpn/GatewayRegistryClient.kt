package com.skyapps.vpn

import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/**
 * Reads the public gateway registry. It never receives tunnel credentials.
 * The API base URL is supplied at build time with SKY_VPN_API_BASE_URL.
 */
object GatewayRegistryClient {
    data class Result(
        val status: String,
        val message: String,
        val gateways: List<String>
    )

    fun check(baseUrl: String): Result {
        val cleanBase = baseUrl.trim().trimEnd('/')
        if (cleanBase.isBlank()) {
            return Result(
                "endpoint_not_configured",
                "The SKY VPN API address has not been configured in this build.",
                emptyList()
            )
        }

        val endpoint = try {
            URL("$cleanBase/api/gateways").also {
                require(it.protocol == "https" && !it.host.isNullOrBlank() && it.userInfo == null) {
                    "HTTPS endpoint required"
                }
            }
        } catch (_: Exception) {
            return Result(
                "configuration_error",
                "The configured API address is invalid. Use a trusted HTTPS address.",
                emptyList()
            )
        }

        var connection: HttpURLConnection? = null
        return try {
            connection = (endpoint.openConnection() as HttpURLConnection).apply {
                requestMethod = "GET"
                connectTimeout = 4000
                readTimeout = 4000
                instanceFollowRedirects = false
                useCaches = false
                setRequestProperty("Accept", "application/json")
            }
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
            val json = JSONObject(body.ifBlank { "{}" })
            val status = json.optString("status", "unknown")
            val message = json.optString("message", "Gateway status response received.")
            val gateways = mutableListOf<String>()
            val array = json.optJSONArray("gateways")
            if (array != null) {
                for (index in 0 until array.length()) {
                    val item = array.optJSONObject(index) ?: continue
                    val region = item.optString("region", "Unknown region")
                    val gatewayStatus = item.optString("status", "unknown")
                    gateways += "$region — $gatewayStatus"
                }
            }
            if (code !in 200..299 && status == "unknown") {
                Result("http_error", "Gateway registry returned HTTP $code.", emptyList())
            } else {
                Result(status, message, gateways)
            }
        } catch (_: Exception) {
            Result(
                "check_failed",
                "Could not reach the SKY VPN gateway registry. Check the API deployment and try again.",
                emptyList()
            )
        } finally {
            connection?.disconnect()
        }
    }
}
