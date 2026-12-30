package com.skyapps.vpn

import android.net.VpnService

/**
 * Declares the Android VPN service boundary only.
 * No TUN interface is established until the WireGuard tunnel integration is added.
 */
class SkyVpnPermissionService : VpnService()
