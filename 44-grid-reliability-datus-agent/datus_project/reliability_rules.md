# Ferncastle Electric reliability reporting rules (business knowledge)

- SAIDI = customer minutes interrupted / customers served. Customers served (system) = 370,300. Never average outage durations.
- SAIFI = customers interrupted / customers served.
- CAIDI = SAIDI / SAIFI (average restoration minutes per interrupted customer).
- Only SUSTAINED interruptions count: 5 minutes or longer. Shorter ones are momentary and go to MAIFI.
- PLANNED maintenance outages are reported separately and are not in SAIDI or SAIFI.
- MAJOR EVENT DAYS (table major_event_days, IEEE 1366 2.5 beta method) are excluded from the regulator figures and reported separately. 2026: August 14 and 15 (derecho windstorm).
- Reporting year to date for 2026 = January 1 to November 30, 2026.
- Always use the governed metrics saidi and saifi for regulator numbers.
