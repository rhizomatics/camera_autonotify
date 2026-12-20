---
icon: material/wrench-outline
title: Troubleshooting
description: Where to look and what to check when Camera Auto Notify doesn't notify as expected, and its known limitations
---

# Troubleshooting

## Repair Issues

Camera Auto Notify uses the Home Assistant repair system to report configuration problems, in *Settings*, *System*, *Repairs*.

## Logging

Camera Auto Notify logs a warning, starting `CAMERA_AUTONOTIFY`, whenever something stops a notification being sent. Look in *Settings*, *System*, *Logs*, and search for `CAMERA_AUTONOTIFY`.

Enable debug logging for Camera Auto Notify to see more detailed operation logs:

```yaml
logger:
  logs:
    custom_components.camera_autonotify: debug
```

## Problem Guide

| What you see | What to check |
| ------------ | ------------- |
| Nothing is notified | Frigate's MQTT on the same broker as Home Assistant's. The camera's *Severity*, *Objects* and *Zones*, which only alerts pass to begin with. Without Supernotify, a warning in the log, *Nothing to notify*, means there are no targets and no phones with the app |
| A camera stays *Retrying setup* | Frigate's integration not set up yet, or MQTT not connected, each said in its status |
| A repair, *The source of … has gone* | Its Frigate server, ONVIF camera, or anpr2mqtt's entity for it, has been removed. Remove the entry, or set the source up again |
| An ONVIF camera, or one of its events, isn't offered | The camera set up in Home Assistant's ONVIF integration, and the event's entity there and enabled. Some cameras only report an event once it first happens. See [ONVIF Cameras](../usage/onvif.md) |
| An ONVIF camera notifies too much | Choose a more specific event, such as a person rather than motion, or a longer *Quiet period*, and check the camera's own sensitivity and detection areas |
| A notification with no picture | The Frigate integration's *notification proxy* switched off or expired, warned of in Global Settings, or Home Assistant's external URL not set. See [When the Image Can't Be Fetched](../usage/how_it_works.md#when-the-image-cant-be-fetched) |
| Frigate's own entities unavailable | Frigate's retained `online` on `frigate/available` missing from the MQTT broker, such as after it restarts with retained messages kept only in memory. Restart Frigate to publish it again |
| Late, or no, GenAI summaries | See [When GenAI Is Late](../usage/genai.md#when-genai-is-late) |


## Known Limitations

- Frigate, OpenALPR, ANPR2MQTT and ONVIF only, so far
- English, French, German, Italian, Spanish, Portuguese (European and Brazilian) and Hindi only so far. Notifications follow the language set for Home Assistant, and the setup screens the browser's. Frigate's object names stay in English unless given names in *Object names*
- Licence plate notifications of their own, Live Activities and editable message text aren't part of this release
- The snapshot and clip links need Frigate's notification proxy, which the Frigate integration has on unless switched off. With it off, notifications have no image and open nothing when tapped, and with an expiry set, older notifications lose them. The setup and settings screens warn of either
- With more than one Frigate server, links name the server by its MQTT `client_id`, as the Frigate integration expects, so each server needs its own
- Links use Home Assistant's external URL, or its internal one if there's none, so away from home a phone only shows the snapshot where the external URL is reachable, such as through Home Assistant Cloud
- Without Supernotify, only the first notification of each review is sent, with no image, since there's nothing an update could take the place of
- Reviews are followed in memory, so one under way when Home Assistant restarts is treated as new if Frigate updates it afterwards
- At least v2.17.1 of Supernotify is required to announce camera notifications properly on Alexa
- At least v2.19.0 of Supernotify is required to send the still image as a fallback when the animated preview can't be had, in e-mail and other deliveries Supernotify fetches the image for, and raises a repair, linking to the camera's settings, when no image can be had at all

### Python and Home Assistant Compatibility

The component automatically runs the entire test suite against the latest Home Assistant, and the version from 6 months before, so that broad range of compatibility is maintained for the majority of Home Assistant users.

2026.2 was the last Home Assistant release to support Python 3.13, which pre-dates the first release of Camera Autonotify, so it has never supported anything less than Python 3.14.
