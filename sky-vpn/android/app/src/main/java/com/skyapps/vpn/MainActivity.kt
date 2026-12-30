package com.skyapps.vpn

import android.app.Activity
import android.content.Intent
import android.net.VpnService
import android.os.Bundle
import android.view.Gravity
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

class MainActivity : Activity() {
    private lateinit var status: TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val scrollView = ScrollView(this).apply {
            isFillViewport = true
            clipToPadding = false
            setBackgroundColor(0xFF071326.toInt())
        }
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(24, 28, 24, 28)
        }
        scrollView.addView(root, ScrollView.LayoutParams(
            ScrollView.LayoutParams.MATCH_PARENT,
            ScrollView.LayoutParams.WRAP_CONTENT
        ))

        val brand = TextView(this).apply {
            text = "♛ SKY VPN"
            textSize = 30f
            setTextColor(0xFF55D9FF.toInt())
            gravity = Gravity.CENTER
        }
        root.addView(brand, matchWidth())

        val tagline = TextView(this).apply {
            text = "A SKY APPS service"
            textSize = 14f
            setTextColor(0xFFB8D8E8.toInt())
            gravity = Gravity.CENTER
        }
        root.addView(tagline, matchWidth())

        val gatewayHeading = TextView(this).apply {
            text = "SERVER AVAILABILITY"
            textSize = 14f
            setTextColor(0xFF55D9FF.toInt())
            gravity = Gravity.CENTER
            setPadding(8, 30, 8, 8)
        }
        root.addView(gatewayHeading, matchWidth())

        val gatewayStatus = TextView(this).apply {
            text = "WESTERN ZAMBIA • KALABO TEST TARGET\\n\\nStatus: NOT CONFIGURED\\n\\nNo VPN gateway is currently available, so there are no servers to select yet. This app will not pretend a server is connected.\\n\\nPlanned field checks: Airtel and MTN in Kalabo. Other regions in Zambia will be checked before nationwide launch."
            textSize = 14f
            setTextColor(0xFFFFFFFF.toInt())
            gravity = Gravity.CENTER
            setPadding(16, 16, 16, 20)
            setBackgroundColor(0xFF10243B.toInt())
        }
        root.addView(gatewayStatus, matchWidth())

        val refreshGatewayButton = Button(this).apply {
            text = "Refresh server availability"
            setOnClickListener {
                isEnabled = false
                text = "Checking servers..."
                gatewayStatus.text = "Checking the SKY VPN gateway registry..."
                Thread {
                    val result = GatewayRegistryClient.check(BuildConfig.SKY_VPN_API_BASE_URL)
                    runOnUiThread {
                        val serverLines = if (result.gateways.isEmpty()) {
                            "No available servers listed."
                        } else {
                            result.gateways.joinToString("\\n")
                        }
                        gatewayStatus.text = "Registry status: ${result.status.uppercase()}\\n\\n${result.message}\\n\\n$serverLines\\n\\nA registry health result is not yet proof of a complete working VPN tunnel."
                        isEnabled = true
                        text = "Refresh server availability"
                    }
                }.start()
            }
        }
        root.addView(refreshGatewayButton, matchWidth())

        status = TextView(this).apply {
            text = "TEST MODE\nVPN gateway not connected yet. No internet traffic is being routed through SKY VPN."
            textSize = 16f
            setTextColor(0xFFFFFFFF.toInt())
            gravity = Gravity.CENTER
            setPadding(8, 48, 8, 32)
        }
        root.addView(status, matchWidth())

        val networkStatus = TextView(this).apply {
            text = NetworkStatus.describe(this@MainActivity)
            textSize = 13f
            setTextColor(0xFFB8D8E8.toInt())
            gravity = Gravity.CENTER
            setPadding(12, 20, 12, 12)
        }
        root.addView(networkStatus, matchWidth())

        val refreshNetworkButton = Button(this).apply {
            text = "Check my current connection"
            setOnClickListener { networkStatus.text = NetworkStatus.describe(this@MainActivity) }
        }
        root.addView(refreshNetworkButton, matchWidth())

        val qualityResult = TextView(this).apply {
            text = "Connection quality: not tested yet. The test uses five small HTTPS requests."
            textSize = 13f
            setTextColor(0xFFB8D8E8.toInt())
            gravity = Gravity.CENTER
            setPadding(12, 16, 12, 12)
        }
        root.addView(qualityResult, matchWidth())

        val testButton = Button(this).apply {
            text = "Run connection quality test"
            setOnClickListener {
                isEnabled = false
                text = "Testing..."
                qualityResult.text = "Testing your current connection. Please wait..."
                Thread {
                    val result = NetworkQualityTester.run()
                    runOnUiThread {
                        val average = result.averageMs?.let { "${it} ms" } ?: "Unavailable"
                        val minimum = result.minimumMs?.let { "${it} ms" } ?: "—"
                        val maximum = result.maximumMs?.let { "${it} ms" } ?: "—"
                        qualityResult.text = "Successful requests: ${result.successful}/${result.total}\nAverage response: $average\nFastest: $minimum • Slowest: $maximum\n${result.message}\n\nThis is a baseline test to Cloudflare, not a VPN speed test."
                        isEnabled = true
                        text = "Run connection quality test"
                    }
                }.start()
            }
        }
        root.addView(testButton, matchWidth())

        val permissionButton = Button(this).apply {
            text = "Review Android VPN permission"
            setOnClickListener { requestVpnPermission() }
        }
        root.addView(permissionButton, matchWidth())

        val note = TextView(this).apply {
            text = "Payments disabled • Demo only\nAirtel and MTN compatibility will be tested from Kalabo before launch."
            textSize = 12f
            setTextColor(0xFF9DB4C8.toInt())
            gravity = Gravity.CENTER
            setPadding(8, 24, 8, 8)
        }
        root.addView(note, matchWidth())

        setContentView(scrollView)
    }

    private fun requestVpnPermission() {
        val intent = VpnService.prepare(this)
        if (intent == null) {
            status.text = "Android VPN permission is already granted. SKY VPN still needs its real gateway and secure tunnel integration."
        } else {
            @Suppress("DEPRECATION")
            startActivityForResult(intent, VPN_PERMISSION_REQUEST)
        }
    }

    @Deprecated("Android callback kept for broad API compatibility")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == VPN_PERMISSION_REQUEST) {
            status.text = if (resultCode == RESULT_OK) {
                "Permission granted. Test mode remains active until the real gateway is connected."
            } else {
                "VPN permission was not granted. You can review it again when ready."
            }
        }
    }

    private fun matchWidth() = LinearLayout.LayoutParams(
        LinearLayout.LayoutParams.MATCH_PARENT,
        LinearLayout.LayoutParams.WRAP_CONTENT
    )

    companion object {
        private const val VPN_PERMISSION_REQUEST = 701
    }
}
