# Incident Postmortem — Caldera North Turbine Trip (INC-2026-0414)

Document ID: INC-2026-0414 | Date: April 14, 2026 | Station: Caldera North (CN-1) | Duration: 31 Hours | Severity: SEV-1

## 1. Incident Timeline and Impact

At 14:22 UTC on April 14, 2026, Caldera North Unit 1 experienced an uncommanded generator breaker trip while carrying 58.4 MW of steady baseload output. The sudden load rejection triggered the overspeed governor successfully, peaking rotor speed at 3,210 RPM without exceeding the 3,300 RPM mechanical bolt trip limit.

Because the regional grid experienced a 58 MW instantaneous deficit, Vespera incurred $41,500 in imbalance settlement charges and lost 1,810 MWh of planned generation across the 31-hour diagnostic and restart window.

## 2. Root Cause Analysis

Initial control-room alarms pointed to a spurious stator ground-fault signal on Protection Relay PR-03. However, forensic waveform extraction from the digital fault recorder revealed that no actual insulation fault occurred inside the generator stator windings.

Instead, a firmware memory-leak defect in protection relay version R-4.18.2 caused the 64G ground-fault ADC buffer to wrap after 412 days of continuous uptime, injecting a phantom 18-volt zero-sequence spike into the trip logic. Because redundant relay PR-04 ran the identical R-4.18.2 firmware build and had been rebooted on the same maintenance date, both relays tripped within 4 milliseconds of each other in a common-mode failure.

## 3. Corrective Actions and Verification

Controls engineers rolled out patched relay firmware version R-4.19.5 across PR-03 and PR-04, which eliminates the 32-bit sample counter overflow and adds an internal watchdog self-check. Secondary injection testing confirmed zero spurious zero-sequence offsets over a simulated 1,000-day clock rollover.

To eliminate future common-mode software trips, Vespera updated its protection standard so that primary and backup generator relays at all three stations must run staggered firmware patch schedules separated by at least 45 days, and redundant relays must never share the same reboot epoch.
