package com.skyapps.vpn

/**
 * Pure selection policy for measured gateway candidates.
 *
 * This does not perform network probes or establish a VPN tunnel. Callers must
 * supply fresh measurements obtained from the device and trusted gateway data.
 */
object GatewaySelector {
    data class Candidate(
        val code: String,
        val region: String,
        val status: String
    )

    data class RankedGateway(
        val candidate: Candidate,
        val medianLatencyMs: Long
    )

    enum class UnavailableReason {
        NO_GATEWAYS,
        NO_ONLINE_GATEWAYS,
        NO_GATEWAY_WITH_VALID_MEASUREMENTS
    }

    data class Selection(
        val best: RankedGateway?,
        val ranked: List<RankedGateway>,
        val unavailableReason: UnavailableReason?
    )

    /**
     * Requires at least three valid samples per gateway. Invalid, stale-by-policy
     * (callers should discard stale samples before passing them), zero, negative,
     * or implausibly high values are excluded. Median reduces the effect of spikes.
     */
    fun select(
        candidates: List<Candidate>,
        latencySamplesMs: Map<String, List<Long>>,
        minimumSamples: Int = 3,
        maximumAcceptedLatencyMs: Long = 60_000L
    ): Selection {
        require(minimumSamples >= 1) { "minimumSamples must be positive" }
        require(maximumAcceptedLatencyMs > 0) { "maximumAcceptedLatencyMs must be positive" }

        if (candidates.isEmpty()) {
            return Selection(null, emptyList(), UnavailableReason.NO_GATEWAYS)
        }

        val online = candidates
            .filter { it.code.isNotBlank() && it.status.equals("online", ignoreCase = true) }
            .distinctBy { it.code }

        if (online.isEmpty()) {
            return Selection(null, emptyList(), UnavailableReason.NO_ONLINE_GATEWAYS)
        }

        val ranked = online.mapNotNull { candidate ->
            val valid = latencySamplesMs[candidate.code]
                .orEmpty()
                .filter { it in 1..maximumAcceptedLatencyMs }
                .sorted()

            if (valid.size < minimumSamples) {
                null
            } else {
                val middle = valid.size / 2
                val median = if (valid.size % 2 == 1) {
                    valid[middle]
                } else {
                    valid[middle - 1] + (valid[middle] - valid[middle - 1]) / 2
                }
                RankedGateway(candidate, median)
            }
        }.sortedWith(
            compareBy<RankedGateway> { it.medianLatencyMs }
                .thenBy { it.candidate.code }
        )

        if (ranked.isEmpty()) {
            return Selection(
                null,
                emptyList(),
                UnavailableReason.NO_GATEWAY_WITH_VALID_MEASUREMENTS
            )
        }

        return Selection(ranked.first(), ranked, null)
    }
}
