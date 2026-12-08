---
icon: material/cancel
description: Guidance on removing Camera AutoNotify from Home Assistant
---

### Removing Camera AutoNotify

1. In *Settings*, *Devices & services*, open *Camera AutoNotify* and delete *Global Settings* first, so the cameras aren't offered again, then delete each camera and zone
2. Remove *Camera AutoNotify* in Marketplace and restart Home Assistant

It adds no automations, scripts or YAML of its own, and changes nothing in Frigate, so there is nothing else to clear up. If you moved from the Frigate blueprint, re-enable its automations to go back to it.
