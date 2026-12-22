# Incident Postmortem — Rift Valley South Reinjection Pressure Surge (INC-2026-0722)

Document ID: INC-2026-0722 | Date: July 22, 2026 | Station: Rift Valley South (RVS-2) | Duration: 38 Hours | Severity: SEV-2

## 1. Event Summary

At 06:11 UTC on July 22, 2026, reinjection header pressure at Rift Valley South spiked from its nominal 24.5 bar to 39.8 bar during a routine pump swap from Pump P-301A to standby Pump P-301B. The high-pressure rupture disk on the surge tank relieved cleanly into the retention pond, preventing pipe-flange failure and avoiding any surface brine release outside containment.

## 2. Root Cause Investigation

Acoustic emission sensors mounted on the discharge manifold captured severe metallic hammering 1.4 seconds prior to the pressure peak. Disassembly of swing check valve CHK-RVS-08 on Pump P-301A revealed a seized hinge-pin bushing coated in hardened iron-silicate scale.

Because CHK-RVS-08 stuck 35 degrees open when P-301A coasted down, reverse flow from the pressurized reinjection header slammed the disk shut violently once P-301B reached full head. That hydraulic water-hammer shockwave propagated 420 meters down the 16-inch carbon-steel line, triggering the surge tank rupture disk and forcing a 38-hour plant curtailment while ultrasonic weld inspections were completed.

## 3. Remediation and Engineering Upgrades

Maintenance replaced the legacy swing check valve with a spring-assisted nozzle check valve rated for non-slam closure in under 45 milliseconds, fabricated with Stellite-6 hardfaced seats resistant to iron-silicate buildup.

Additionally, the VFD control sequence for pumps P-301A and P-301B was reprogrammed to execute a 25-second overlapping soft-ramp transfer rather than a step switchover, reducing transient header pressure spikes to less than 1.2 bar during subsequent live tests.
