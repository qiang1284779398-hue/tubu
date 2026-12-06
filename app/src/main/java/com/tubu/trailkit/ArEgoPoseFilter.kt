package com.tubu.trailkit

import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.hypot
import kotlin.math.sin

data class ArEgoPose(
    val latitude: Double,
    val longitude: Double,
    val progressMeters: Double,
    val snappedLatitude: Double,
    val snappedLongitude: Double,
    val bearingDegrees: Double,
    val isLaneLocked: Boolean
)

/**
 * Stabilizes the AR camera's world origin (ego-pose) between 1 Hz GPS updates.
 *
 * Car AR-HUDs remain rock-solid because they damp lateral GPS jitter when the user
 * is on-route and interpolate forward motion smoothly between GPS ticks.
 */
internal class ArEgoPoseFilter(
    private val laneLockRadiusMeters: Double = 3.5,
    private val lateralTauSeconds: Double = 1.6,
    private val longitudinalTauSeconds: Double = 0.65,
    private val maxExtrapolationSeconds: Double = 1.0
) {
    private var filteredLat: Double? = null
    private var filteredLon: Double? = null
    private var filteredProgress: Double = 0.0
    private var lastGpsTimestampNanos: Long = 0L
    private var lastMatch: RouteMatch? = null
    private var lastSpeedMps: Double = 0.0
    private var lastSnapLimitMeters: Double = 12.0

    @Synchronized
    fun updateGps(
        latitude: Double,
        longitude: Double,
        speedMps: Double,
        timestampNanos: Long,
        match: RouteMatch?,
        routeSnapLimitMeters: Double
    ) {
        if (!latitude.isFinite() || !longitude.isFinite()) return
        val clampedSpeed = if (speedMps.isFinite() && speedMps >= 0.35) speedMps.coerceIn(0.0, 3.2) else 0.0
        lastSpeedMps = clampedSpeed
        lastSnapLimitMeters = routeSnapLimitMeters.coerceAtLeast(laneLockRadiusMeters + 1.0)

        val targetLat: Double
        val targetLon: Double
        if (match != null) {
            val attraction = computeLaneAttraction(match.distanceMeters, lastSnapLimitMeters)
            targetLat = latitude + (match.snappedLat - latitude) * attraction
            targetLon = longitude + (match.snappedLon - longitude) * attraction
        } else {
            targetLat = latitude
            targetLon = longitude
        }

        val prevLat = filteredLat
        val prevLon = filteredLon
        if (prevLat == null || prevLon == null || lastGpsTimestampNanos <= 0L) {
            filteredLat = targetLat
            filteredLon = targetLon
            filteredProgress = match?.progressMeters ?: 0.0
            lastGpsTimestampNanos = timestampNanos
            lastMatch = match
            return
        }

        val dt = ((timestampNanos - lastGpsTimestampNanos).coerceAtLeast(0L) / 1_000_000_000.0)
            .coerceIn(0.02, 4.0)
        // Reset if the fix jumped abnormally (> 40 m) e.g. after signal reacquisition.
        val jumpMeters = approxDistanceMeters(prevLat, prevLon, targetLat, targetLon)
        if (jumpMeters > 40.0) {
            filteredLat = targetLat
            filteredLon = targetLon
            filteredProgress = match?.progressMeters ?: filteredProgress
        } else {
            val alphaLon = 1.0 - exp(-dt / longitudinalTauSeconds)
            val alphaLat = 1.0 - exp(-dt / lateralTauSeconds)
            val alpha = if (match != null && match.distanceMeters <= laneLockRadiusMeters) alphaLon else alphaLat
            filteredLat = prevLat + (targetLat - prevLat) * alpha
            filteredLon = prevLon + (targetLon - prevLon) * alpha
            if (match != null) {
                filteredProgress += (match.progressMeters - filteredProgress) * alphaLon
            }
        }

        lastGpsTimestampNanos = timestampNanos
        lastMatch = match
    }

    /**
     * Returns the smoothly extrapolated ego-pose for the current render frame timestamp.
     */
    @Synchronized
    fun sampleAt(nowNanos: Long, route: PreparedRoute?): ArEgoPose? {
        val baseLat = filteredLat ?: return null
        val baseLon = filteredLon ?: return null
        val match = lastMatch ?: return null

        val elapsed = if (lastGpsTimestampNanos > 0L && nowNanos > lastGpsTimestampNanos) {
            ((nowNanos - lastGpsTimestampNanos) / 1_000_000_000.0).coerceIn(0.0, maxExtrapolationSeconds)
        } else 0.0

        val advanceMeters = if (lastSpeedMps >= 0.45) lastSpeedMps * elapsed else 0.0
        val currentProgress = if (route != null) {
            (filteredProgress + advanceMeters).coerceIn(0.0, route.totalMeters)
        } else {
            filteredProgress + advanceMeters
        }

        val bearingRad = Math.toRadians(match.bearingDegrees)
        val cosLat = cos(Math.toRadians(baseLat)).coerceAtLeast(0.01)
        val dNorth = advanceMeters * cos(bearingRad)
        val dEast = advanceMeters * sin(bearingRad)
        val outLat = baseLat + Math.toDegrees(dNorth / 6371000.0)
        val outLon = baseLon + Math.toDegrees(dEast / (6371000.0 * cosLat))

        val laneLocked = match.distanceMeters <= laneLockRadiusMeters
        val snapped = if (route != null && advanceMeters > 0.01) {
            routeMatchAtProgress(route, currentProgress)?.let { it.snappedLat to it.snappedLon }
                ?: (match.snappedLat to match.snappedLon)
        } else {
            match.snappedLat to match.snappedLon
        }

        return ArEgoPose(
            latitude = outLat,
            longitude = outLon,
            progressMeters = currentProgress,
            snappedLatitude = snapped.first,
            snappedLongitude = snapped.second,
            bearingDegrees = match.bearingDegrees,
            isLaneLocked = laneLocked
        )
    }

    @Synchronized
    fun reset() {
        filteredLat = null
        filteredLon = null
        filteredProgress = 0.0
        lastGpsTimestampNanos = 0L
        lastMatch = null
        lastSpeedMps = 0.0
    }

    private fun computeLaneAttraction(distanceMeters: Double, snapLimitMeters: Double): Double {
        if (distanceMeters <= laneLockRadiusMeters) return 0.92
        val span = (snapLimitMeters - laneLockRadiusMeters).coerceAtLeast(1.0)
        val t = ((snapLimitMeters - distanceMeters) / span).coerceIn(0.0, 1.0)
        return 0.92 * t * t
    }

    private fun approxDistanceMeters(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
        val cosLat = cos(Math.toRadians((lat1 + lat2) * 0.5)).coerceAtLeast(0.01)
        val dy = Math.toRadians(lat2 - lat1) * 6371000.0
        val dx = Math.toRadians(lon2 - lon1) * 6371000.0 * cosLat
        return hypot(dx, dy)
    }
}
