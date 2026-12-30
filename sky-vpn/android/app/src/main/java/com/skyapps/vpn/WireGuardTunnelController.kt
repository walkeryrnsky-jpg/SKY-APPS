package com.skyapps.vpn

import android.content.Context
import com.wireguard.android.backend.GoBackend
import com.wireguard.android.backend.Tunnel
import com.wireguard.config.Config
import java.io.BufferedReader
import java.io.StringReader
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/**
 * Adapter around the official WireGuard userspace backend.
 * Config must be issued by the authenticated SKY VPN control plane over HTTPS.
 * Never place private keys or complete tunnel configs in source control or logs.
 */
class WireGuardTunnelController(context: Context) {
    private val backend = GoBackend(context.applicationContext)
    private val worker: ExecutorService = Executors.newSingleThreadExecutor()

    private val tunnel = object : Tunnel {
        override fun getName(): String = "SKY VPN"
        override fun onStateChange(newState: Tunnel.State) = Unit
    }

    fun connect(configText: String, callback: (Result<Unit>) -> Unit) {
        worker.execute {
            val result = runCatching {
                require(configText.isNotBlank()) { "No VPN configuration was supplied." }
                require(configText.length <= MAX_CONFIG_CHARS) { "VPN configuration is too large." }
                val config = Config.parse(BufferedReader(StringReader(configText)))
                backend.setState(tunnel, Tunnel.State.UP, config)
                check(backend.getState(tunnel) == Tunnel.State.UP) {
                    "WireGuard did not enter the connected state."
                }
            }
            callback(result)
        }
    }

    fun disconnect(callback: (Result<Unit>) -> Unit) {
        worker.execute {
            callback(runCatching {
                backend.setState(tunnel, Tunnel.State.DOWN, null)
            })
        }
    }

    fun close() {
        worker.shutdown()
    }

    companion object {
        private const val MAX_CONFIG_CHARS = 16_384
    }
}
