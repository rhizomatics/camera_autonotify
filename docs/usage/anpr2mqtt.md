---
icon: material/car-search-outline
description: anpr2mqtt's plates and other events, such as a face, from ANPR/ALPR and other cameras' uploaded images, notified with the plate's history, DVLA details and image, with no automation.
---
# anpr2mqtt

[anpr2mqtt] reads what cameras upload by FTP or to a NAS, and publishes it on MQTT. It does three things:

1. **Plates from ANPR/ALPR cameras**: it listens for the images an ANPR/ALPR camera uploads by FTP, or to a NAS, and reads the plate from each, with optional OCR to read some of the camera's own analysis, like direction or speed.
2. **Frigate's plates, enhanced**: it can listen for Frigate plate messages, and enrich them. Not needed when using Camera Auto Notify
3. **Any other detection** a camera can make that results in an image sent by FTP or to a NAS, such as a face, or a line crossed

## Setting Up

- **What you need**: anpr2mqtt 1.3.0 or later, 1.4.0 for other events, with its Home Assistant devices on (`device_creation`, as it comes). Each anpr2mqtt camera is then found and offered as *Discovered*, so its setup can import from anpr2mqtt, unless *Set up without asking* is on in *Advanced - anpr2mqtt*. Frigate isn't needed
- **What's sent**: details of the vehicle as a JSON payload on an MQTT topic, and the image itself as a binary payload on a different topic. See [Home Assistant Integration](https://anpr2mqtt.rhizomatics.org.uk/usage/homeassistant/) for the details. This can also include an area for the camera to show up as for Home Assistant, and the identity of the linked camera.
- **Headline**: the vehicle and where, named by its description, or else its category, or else its colour and make from the DVLA, such as *Red Peugeot at Driveway*, or else *Unknown vehicle JX123YYZ at Driveway*

Each anpr2mqtt camera has one entry for its plates, and one for each of its other events, all found from the same
anpr2mqtt device. A camera that only uploads faces has no plate entry.

## Plates

Each sighting is notified as it comes, once for the same plate in the same visit, titled by the vehicle and where,
with the plate, how often and when it was seen before, and the DVLA's details. A Frigate sighting anpr2mqtt
enriched has Frigate's snapshot, and its clip when tapped, and otherwise anpr2mqtt's own image of the plate.

| Setting | Default | What it does |
| ------- | ------- | ------------ |
| Choose the linked camera automatically | On | Finds the same camera in Frigate, UniFi Protect, Viseron or Blue Iris, by what anpr2mqtt says of it, its area or its name, for its name in notifications and Supernotify's camera snooze. Never anpr2mqtt's own camera, nor the same camera by ONVIF |
| Linked camera | None | Chosen instead, where it isn't found automatically |
| Use anpr2mqtt's own classification | On | Keeps anpr2mqtt's known, dangerous and ignored, history and DVLA details. Off, sightings are classified here with the [vehicle categories](vehicles.md#enriching-the-plate), as Frigate's plates are |
| Dangerous vehicles | Critical | The priority of each kind, or *Don't notify* |
| Unknown vehicles | High | |
| Known vehicles | As anpr2mqtt says | The priority anpr2mqtt gives the vehicle's target or group, or else medium |
| Ignored vehicles | Don't notify | |
| Scenarios for each kind | None | Supernotify scenarios applied to that kind only |
| Targets | The usual | Who and what is notified |

## Other Events


From anpr2mqtt 1.4.0, any other event a camera uploads images for, such as a face or a scene change, set up in
anpr2mqtt by its `target_type` (see its [Other Events](https://anpr2mqtt.rhizomatics.org.uk/usage/camera/#other-events)),
is an `event` entity, found and set up here as a source of its own, as Frigate's cameras are. Each is notified as
it fires, titled by anpr2mqtt's `description` at the linked camera, such as *Face at Front*, with the event's image.

| Setting | Default | What it does |
| ------- | ------- | ------------ |
| Linked camera | Found | As for plates |
| Quiet period | 30 seconds | Not notified again within this long, since one can't be told from the next. Not needed where anpr2mqtt's `min_event_gap_seconds` is set |
| Priority | Medium | Or *Don't notify* |
| Supernotify scenarios | None | Added to each, for scenarios of your own to act on |

For example, to hear of faces only while the alarm is set, choose `face_seen` in *Supernotify scenarios*, and in
Supernotify:

```yaml
face_seen: {}
quiet_faces_at_home:
  conditions:
    - condition: template
      value_template: "{{ 'face_seen' in applied_scenarios }}"
    - condition: state
      entity_id: alarm_control_panel.home_alarm_control
      state: disarmed
  delivery:
    .*:
      enabled: false
```

A second image, such as the whole scene beside the face, waits on Supernotify's
[`extra_images`](https://github.com/rhizomatics/supernotify/issues/348).

## Avoiding Duplicate Notifications

The same car arriving can be notified twice: by the Frigate camera's review, *Car detected at Driveway*, updated with the plate where Frigate knows it, and by anpr2mqtt's sighting, *Joe's Pickup at Driveway*, with the DVLA's details. anpr2mqtt itself, and Frigate's plate recognition (ANPR/ALPR), carry on as they are, since it's only the notification that's to be switched off.

anpr2mqtt reading the same plate from both Frigate and an ANPR/ALPR camera's images is already notified once, as the same plate in the same visit. So it's the Frigate camera's notification of the car to switch off, in the Frigate camera's settings here, by either:

- leaving `car` out of *Objects*, choosing the others you still want notified, so the camera notifies people and the rest but not cars, which anpr2mqtt notifies instead
- or switching off *Notify recognised faces and plates*, in *Timing*, to keep the camera's car notification, but not its update when Frigate recognises the plate. This stops the update for a recognised face too

## LLM Vision

With [LLM Vision](llm_vision.md) installed and an AI provider added, each anpr2mqtt entry has a *Vision Analysis*
section, collapsed until opened, to choose which of the camera's plates and other events are analysed, by which
analyzer, the image or the video analyzer, and how, as set out in [Vision Analysis](vision_analysis.md#the-options).
The choice is the camera's, the same in each of its entries. Each notification chosen says what LLM Vision says is going on around the plate or face, such
as a delivery van backing up. See
[anpr2mqtt Cameras](llm_vision.md#anpr2mqtt-cameras).

## Health

anpr2mqtt going unavailable is notified, and again when it's back, with the timing of the Frigate health checks, so
a short restart isn't.

[anpr2mqtt]: https://anpr2mqtt.rhizomatics.org.uk
