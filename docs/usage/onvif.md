---
icon: material/cctv
description: ONVIF cameras, discovered automatically, notified by those you choose of the events they report themselves, such as motion, a person or a line crossed.
---
# ONVIF Cameras

Many cameras detect motion, people or lines crossed by themselves, and report it by ONVIF. Home Assistant's [ONVIF](https://www.home-assistant.io/integrations/onvif/) integration makes an entity of each such event, and Camera Auto Notify can notify those you choose, with the camera's image, and no automation.

A camera's own detection is often noisy, or unreliable, next to [Frigate](https://frigate.video) or another tool made for it. So though ONVIF cameras are found automatically, as the other sources are, none of their events is chosen to begin with, and nothing is notified until you choose it.

## Adding a Camera

1. Set the camera up in Home Assistant's ONVIF integration, if it isn't already
2. In *Settings*, *Devices & services*, it's offered as *Discovered*, once it has an event to notify. Choose *Add*, or *Ignore*
3. Choose the events to notify

To not be offered ONVIF cameras at all, turn off *Find automatically* in *Advanced - ONVIF* in *Global Settings*. Any can still be added with *Add camera* on Camera Auto Notify's page, as can one ignored before.

Only events the camera has an enabled entity for in Home Assistant are listed. Some cameras only report an event once it first happens, so set it off, then look again in the camera's settings. Readings such as processor usage or the last reboot aren't events, so aren't offered.

## Cameras in Frigate Too

The same camera is often in both, Frigate for detection, and ONVIF for a dashboard or for what only the camera's own hardware knows. Both can be added here, and work together:

- **Events**: leave motion, people and vehicles to Frigate, and choose only what it can't see, such as a doorbell's button, a digital input, a relay, tampering or storage failure, or you'll be told twice. Or choose *Ignore* if ONVIF is only for a dashboard
- **Image**: Frigate's camera is used where it has the same name as the ONVIF one, so Supernotify's camera snooze covers both. It's shown already chosen as *Camera* in the settings. If it wasn't found, choose it there
- **Offline**: when Frigate has no video from the camera either, only Frigate's notification is sent. When only ONVIF has stopped, so its events would be missed, that's notified by itself

## Events

| Event in Home Assistant | Notified as |
| ----------------------- | ----------- |
| Motion alarm, field detection, cell motion detection, motion region detector | Motion |
| Human shape detection | Person |
| Line crossing | Line crossed |
| Detected sound | Sound |
| Digital input, such as a doorbell's button on some cameras | Digital input |
| Relay triggered | Relay |
| Tamper detector | Tampering |
| Global scene change | Scene change |
| Image too blurry, too dark or too bright | Image too blurry, too dark or too bright |
| Storage failure | Storage failure |
| Recording job state | Recording |

Some makers have more, such as a person, vehicle, pet, face, visitor, intrusion, or a package delivered or collected. Any event not known here is notified by its entity's name.

Each is said with the camera's name, such as "Person at Driveway", in Home Assistant's language. To have an event called something else, rename its entity, such as a digital input as "Doorbell", and to have the camera called something else, rename its entry.

An event is notified as it starts, not when it ends, nor when an event already under way is seen again after Home Assistant restarts or the camera reconnects.

## Settings

| Setting | Default | What it does |
| ------- | ------- | ------------ |
| Events | Those chosen | Which events are notified. A specific one, such as a person, is usually quieter than motion |
| Camera | The same camera in Frigate, by its name, or else the ONVIF camera's own, shown already chosen | The camera whose image is in each notification, with Supernotify. Left as the one found, it follows whatever is found later |
| Quiet period | 60 seconds | How long before the same event is notified again. Every kind of motion counts as the same, since a camera often reports one movement several ways |
| Priority | Medium | For every event chosen |
| Supernotify scenarios | None | Applied to each notification. Shown with Supernotify |
| Notify when offline | On | Notify when Home Assistant can't reach the camera, and again when it's back. See [Health Checks](health.md) |
| Targets | The usual | As for any [camera](../configuration/settings.md) |
