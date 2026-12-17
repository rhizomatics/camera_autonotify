---
icon: material/cancel
description: Guidance on removing Camera Auto Notify from Home Assistant
---

# Removing Camera Auto Notify

1. In *Settings*, *Devices & services*, open *Camera Auto Notify* and delete *Global Settings* first, so the cameras aren't offered again, then delete each camera and zone
2. Remove *Camera Auto Notify* in Marketplace and restart Home Assistant

It adds no automations, scripts or YAML of its own, and changes nothing in Frigate, so there is nothing else to clear up. If you moved from the Frigate blueprint, re-enable its automations to go back to it.
