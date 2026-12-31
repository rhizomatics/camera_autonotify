---
icon: material/cellphone
description: Mobile notifications for camera alerts
---

# Mobile Notifications

One of the Home Assistant [Companion Application](https://companion.home-assistant.io) is required for mobile push notifications.

!!! info
    Despite being *mobile* notifications, the Companion app and mobile notifications also work on macOS laptops and desktops. There is also [Apple Watch](https://companion.home-assistant.io/docs/apple-watch/), which supports Camera Auto Notify notifications, although there is not yet any specific watch support, nor for Carplay.

## Actions

With Supernotify, each notification on a phone has buttons for what Frigate can do with the review:

- *Keep clip*, exporting the recording around it in Frigate, 10 seconds either side, where it stays until you delete it. Tapped while it's still going on, it's exported once it's over, or after 15 minutes
- *Mark reviewed*, in Frigate's own UI
- *Submit to Frigate+*, sending the snapshot to improve its model

Which actions are offered is set by *Actions* in *Global Settings*, all of them to begin with, and each camera or zone can choose its own. Only those Frigate can do are offered: Frigate+ where it's set up and the camera saves snapshots, and keeping the clip where the camera records. Exports are under *Export* in Frigate's own UI, and take up disk space until deleted there. Switch off any that doesn't work for you, or that you'd rather not have taking a place among a phone's buttons. They're on phones only for now, not in e-mail.

## More Help

See the [Actionable Notifications](https://companion.home-assistant.io/docs/notifications/actionable-notifications/) from Home Assistant.
