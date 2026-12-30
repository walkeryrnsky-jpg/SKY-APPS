package com.skyapps.vpn

import java.net.HttpURLConnection
import java.net.URL
import kotlin.math.roundToInt

/**
 * Tiny baseline connectivity check against Cloudflare's public trace endpoint.
 * Five small HTTPS requests; this does not measure VPN throughput or carrier speed.
 */
object NetworkQualityTester {
    private const val PROBE_URL = "https://www.cloudflare.com/cdn-cgi/trace"
    private const val PROBE_COUNT = 5

    data class Result(
        val successful: Int,
        val total: Int,
        val averageMs: Int?,
        val minimumMs: Int?,
        val maximumMs: Int?,
        val message: String
    )

    fun run(): Result {
        val samples = mutableListOf<Long>()
        repeat(PROBE_COUNT) {
            var connection: HttpURLConnection? = null
            try {
                connection = (URL(PROBE_URL).openConnection() as HttpURLConnection).apply {
                    requestMethod = "GET"
                    connectTimeout = 5000
                    readTimeout = 5000
                    instanceFollowRedirects = true
                    useCaches = false
                    setRequestProperty("Cache-Control", "no-cache")
                    setRequestProperty("User-Agent", "SKY-VPN-Connection-Test/1.0")
                }
                val start = System.nanoTime()
                val code = connection.responseCode
                if (code in 200..299) {
                    connection.inputStream.use { stream ->
                        val buffer = ByteArray(256)
                        stream.read(buffer)
                    }
                    samples += (System.nanoTime() - start) / 1_000_000
                }
            } catch (_: Exception) {
                // Count a failed probe; do not expose URLs, headers or exception details.
            } finally {
                connection?.disconnect()
            }
        }

        val average = if (samples.isNotEmpty()) samples.average().roundToInt() else null
        val minimum = samples.minOrNull()?.toInt()
        val maximum = samples.maxOrNull()?.toInt()
        val summary = when {
            samples.isEmpty() -> "No test requests succeeded. Check your internet connection and try again."
            samples.size < PROBE_COUNT -> "Some requests failed. Your connection may be unstable."
            average!! < 150 -> "Good baseline response time."
            average < 350 -> "Moderate baseline response time."
            else -> "High baseline response time."
        }
        return Result(samples.size, PROBE_COUNT, average, minimum, maximum, summary)
    }
}
