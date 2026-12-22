# Vespera Geothermal Power — Grid Interconnection and SCADA Telemetry Specification

Document ID: SPEC-GRID-022 | Version: 3.4 | Applies To: Substation Interconnects (CN-1, RVS-2, BR-3)

## 1. Frequency Droop and Primary Response

All Vespera synchronous generators must participate in primary frequency regulation with an active governor deadband of plus or minus 0.015 Hz around nominal 50.00 Hz. Caldera North (CN-1) and Rift Valley South (RVS-2) operate at a 4.0 percent permanent droop setting, whereas Basalt Ridge (BR-3) operates at a 5.0 percent droop setting due to reservoir wellhead pressure sensitivity.

When grid frequency drops below 49.85 Hz, each unit must deliver at least 90 percent of its contracted primary reserve response within 12 seconds and sustain output for a minimum of 15 minutes.

## 2. Reactive Power and Voltage Regulation

Generators must maintain continuous reactive power capability across a power factor range of 0.90 lagging (over-excited) to 0.95 leading (under-excited) at rated megawatt output. Automatic Voltage Regulators (AVR) operate in closed-loop terminal voltage control with a 0.5 percent voltage-regulation band.

## 3. Substation Protection and Breaker Identifiers

The 132 kV transmission tie line at Basalt Ridge connects through SF6 gas-insulated circuit breaker SUB-BR3-52A, equipped with dual fiber-optic line differential relays (87L) operating at 2.4-millisecond fault-clearing pickup.

Annual breaker timing tests must confirm main contact opening time under 32 milliseconds and SF6 gas density pressure above 6.1 bar gauge at 20 degrees Celsius.

## 4. IEC-61850 Telemetry and Failover Polling

Real-time analog measurements (MW, MVAr, kV, Hz) stream to the regional Transmission System Operator via redundant IEC-61850 MMS links at a 2-second scan rate, while digital breaker status changes push via spontaneous GOOSE reporting within 20 milliseconds.

If the primary fiber telemetry ring loses heartbeat for more than 6 seconds, the substation gateway automatically fails over to the encrypted microwave backhaul link at a reduced 4-second polling interval and raises SCADA alarm TEL-FAIL-02.
