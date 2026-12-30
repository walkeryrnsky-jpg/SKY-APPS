package com.skyapps.vpn

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities

/**
 * Read-only diagnostics for the phone's existing internet connection.
 * This never starts a VPN, changes mobile data, or requests bundle details.
 */
object NetworkStatus {
    fun describe(context: Context): String {
        val manager = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val network = manager.activeNetwork
            ?: return "Network: disconnected\nInternet: unavailable\nConnect your normal Wi-Fi or mobile data to run a test."

        val capabilities = manager.getNetworkCapabilities(network)
            ?: return "Network: checking\nInternet: status unavailable"

        val transport = when {
            capabilities.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "Mobile data"
            capabilities.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "Wi-Fi"
            capabilities.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) -> "Ethernet"
            capabilities.hasTransport(NetworkCapabilities.TRANSPORT_VPN) -> "Another VPN"
            else -> "Other network"
        }
        val internet = if (
            capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) &&
            capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
        ) "Available" else "Not yet verified"
        val metered = if (manager.isActiveNetworkMetered) "Metered connection" else "Not reported as metered"

        return "Network: $transport\nInternet: $internet\nData use: $metered\n\nSKY VPN does not read your bundle balance or change your data plan."
    }
}
