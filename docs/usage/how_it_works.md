---
icon: material/cogs
description: Details of how notifications are sourced and sent on.
---
# How It Works

## What Gets Sent

Nothing is polled. Frigate publishes each review over MQTT as it starts, changes and ends, and a notification goes out as soon as one matches the settings, held back only by the *Timing* settings.

The title says what was seen and where, such as "Person detected at Barn Door", by the zones the review entered for a camera, or the camera's name when none, and the zone's name for a zone. Under it goes what Frigate knows of the review's objects beyond the review, as far as it knows yet, such as "48 km/h - AB12CDE - Royal Mail", until Frigate's GenAI describes or summarises the review, which then says more instead. See [What Frigate Knows](#what-frigate-knows).

What a voice assistant or speaker says, by Supernotify's spoken message, is the headline alone, or with GenAI's summary or description after it, being written to be read, never the facts, which are for reading, not hearing.

| When                                     | With Supernotify                                                   | Without                |
| ---------------------------------------- | ------------------------------------------------------------------ | ---------------------- |
| A review starts that matches the settings | A notification with the snapshot, `high` priority for an alert and `medium` for a detection | A plain text notification |
| A review that didn't match, then does, such as a detection raised to an alert | The same, as a first notification | The same |
| An object that matches enters a zone, and Frigate has no review of it after *Wait for a review* | The same, as a first notification. See [Objects Not Yet Reviewed](#objects-not-yet-reviewed) | The same |
| The review of that object comes | An update, taking the place of the object's notification, with the review's clip | Nothing |
| Something new is seen in the review, or a new zone entered, or a face or plate recognised | An update, taking the place of the last notification for that review, silently unless *Sound only the first* is off | Nothing |
| The review ends, with *Notify when over* on | A last update, its title ending "now ended" | Nothing |
| Frigate describes an object in the review | An update with the description, after [rules](genai.md#rules) | Nothing |
| Frigate summarises the review | An update with its title and summary, at its threat level's priority | Nothing |

With Supernotify, each notification:

- shows the snapshot of the review, or the *Image* chosen instead, and opens the clip when tapped, played from Frigate as HLS. See [When the Image Can't Be Fetched](#when-the-image-cant-be-fetched)
- has a *View snapshot* button, and the buttons of the [*Actions*](../usage/mobile_notifications.md#actions) chosen, such as *Keep clip* and *Mark reviewed*
- is grouped with the others of the same camera
- passes the camera entity, so Supernotify's camera snooze works
- with Supernotify v2.22.0 or later, says where it came from as its [`source`](https://supernotify.rhizomatics.org.uk/latest/usage/notifying/#saying-where-a-notification-came-from): this integration, the camera, and the event in Frigate, the review, or the object for a description or an object not yet reviewed, so a notification in Supernotify's archive can be traced back to Frigate. A plate or other event from anpr2mqtt 1.5.0 or later is traced by anpr2mqtt's own `event_id`, or by Frigate's object where the plate was read through Frigate

Rules, added under *Global Settings*, can change the priority of any notification by what it says, silence it, or apply Supernotify scenarios. See [GenAI Notifications](genai.md#rules).

Priority, critical alerts, sounds, who is told, snoozing, the archive and scenarios are all Supernotify's, so set them up there once rather than per camera.

### Objects Not Yet Reviewed

Frigate leaves an object out of reviews until it has moved, by its own measure, and while it's stationary. A car
that stops as it comes into view, at the edge of the frame, may not count as having moved, so it's reviewed only
when it moves off, minutes later, or for a van parked while its driver works, most of an hour later. Frigate still
reports the object over MQTT from the start, so its notification is sent from that, once it's in a zone and not
stationary, as the review would be, and once only. The review takes it over when it comes.

Its image is the object's snapshot, but there's no clip to open until the review comes, and *View snapshot* finds
nothing once Frigate has dropped an object that never moved. Set *Notify from* to *Reviews only*, in the camera's
*Advanced - Frigate* settings, to wait for reviews.

### What Frigate Knows

A review only says what was seen, where, and who or what was recognised. Frigate knows more of each object in it,
and says so over MQTT as the object moves, which is kept and said under the headline:

| Fact | From | Said as |
|------|------|---------|
| Speed | A zone with `distances` set, for a vehicle | The highest speed of a car, motorcycle, bus, truck or van seen, not of a person or animal walking through the zone, such as "48 km/h" or "30 mph", since Frigate's own speeds at the end are of the object slowing to a stop. Said in *Speed unit*, in *Global Settings*: automatically mph where roads are signed in it, by Home Assistant's country, such as the UK and US, or where its units aren't metric, and km/h otherwise, whatever unit Frigate uses |
| A plate read | Frigate's licence plate recognition (ANPR/ALPR) | The plate, where Frigate doesn't know it. A known plate is the review's sub label already |
| Attributes | Such as a delivery company's logo, with a Frigate+ model whose attributes the camera tracks, or object classification | "Royal Mail", named by *Object names* where given |
| A face not recognised | Face recognition, a person whose face Frigate saw but didn't recognise, at its own `recognition_threshold` | "Face not recognised". A person whose face it never saw says nothing |
| Stopped | The tracked object having stopped, after its highest speed where there is one | "Stopped", such as "8 mph - Stopped" |
| States | The camera's state classification, from Frigate 0.17 | Such as "Gate: open". From Frigate 0.19, one that changed during the review, or up to 5 seconds before it, says so, such as "Gate: now open, was closed" |

Each comes only where Frigate has it set up, so there's nothing to switch on here. They're said in each notification
as it goes, the first, its updates, and the last with *Notify when over*, which says most, by when the object has
passed. Rules still match the headline, not these.

### Who's Home, and the Alarm

How much a camera notification matters depends on who's home and whether the alarm is set: a person at the door is
routine in the afternoon with everyone in, and urgent at night with the house armed. Camera Auto Notify sends every
notification through Supernotify, so this can be decided there, once, for every camera, with no automations.

- **Scenarios** in Supernotify apply when their conditions are met, checked as each notification is sent. A condition
  can be any Home Assistant condition, so an `alarm_control_panel` state, a `person` being home or away, or
  Supernotify's own `occupancy`, such as `ALL_AWAY` or `LONE_HOME`, and the time of day. A scenario can switch
  deliveries on or off, such as announcing on speakers or sounding a chime only while armed, and raise the priority,
  up to `critical` so it breaks through a phone's silent mode. See
  [Scenarios](https://supernotify.rhizomatics.org.uk/latest/configuration/scenarios/) and
  [Conditions](https://supernotify.rhizomatics.org.uk/latest/configuration/conditions/).
- **People**: Supernotify knows who's home from their `person` entities, and a delivery can go only to those who are
  home, or only to those who are away, so a speaker announcement is heard by whoever's in, and a phone notification
  reaches whoever's out. See [People](https://supernotify.rhizomatics.org.uk/latest/configuration/people/).

For example, the conditions of a scenario for when the alarm is set at night, from Supernotify's own docs, to which the deliveries and priority it changes are added:

```yaml
more_attention:
  conditions:
    condition: and
    conditions:
      - not:
          - condition: state
            entity_id: alarm_control_panel.home_alarm_control
            state: disarmed
      - condition: time
        after: "21:30:00"
        before: "06:30:00"
```

[Auto Arm](https://autoarm.rhizomatics.org.uk) keeps the alarm control panel's state right without anyone having to
remember. It arms and disarms it from who's home, sunrise and sunset, and calendar events, with buttons, mobile
actions and voice commands for changing it by hand, so the scenarios above follow along by themselves.

It can also switch Frigate's own profile as the alarm state changes, from Frigate 0.18, so Frigate itself watches
differently when the house is empty: more cameras or zones raising alerts, say, or indoor cameras recording only
while `armed_away`. A Frigate profile named after an alarm state is used for it, or one named `armed` for any of the
armed states, and Frigate goes back to its base config when disarmed. A profile chosen by hand in Frigate is left
alone. See [Frigate Profile Switching](https://autoarm.rhizomatics.org.uk/configuration/frigate/).

Together, with nothing per camera: everyone leaves, Auto Arm arms the house, Frigate switches to its `armed_away`
profile and alerts on more, and Supernotify sends those alerts as `critical` to everyone's phone, while the same
camera notifications stay quiet and routine when someone's home.


### Video on iPhones

The clip is never attached to the notification. Attached as `clip.mp4`, an iPhone shows the snapshot only some of the time, and a Frigate clip is often too large for it to play from the notification. Attached as the HLS playlist, it shows no image at all. So every notification has the snapshot, or the *Image* chosen instead, as its image, and opening it plays the clip, on iPhones and Android phones alike. This replaces the
[Apple push fix](https://supernotify.rhizomatics.org.uk/latest/recipes/fix_frigate_apple_push/), which isn't needed here.

### When the Image Can't Be Fetched

The image of a notification comes from Frigate, through the Frigate integration's notification proxy, and now and
then it can't be had: the animated preview before Frigate has the frames for it, a snapshot of an event Frigate has
since deleted, Frigate not answering, or the proxy switched off or its links expired.

- **On a phone**, the phone fetches the image itself, so one that can't be fetched shows no picture, and tapping the
  notification still opens the clip where Frigate has it
- **In e-mail, and other deliveries Supernotify fetches the image for**, before Supernotify v2.19.0, it's sent without
  a picture. From v2.19.0:
    - the animated preview is sent with the camera's still image behind it, its *Image*, or the snapshot with its box,
      tried in turn, so a preview Frigate can't make is replaced by the still image of the event
    - each is tried at the address a phone uses, then at Home Assistant's own, for when it can't reach itself at
      the first, such as without hairpin NAT
    - if none of them can be had, Supernotify takes a picture from the camera instead, its live view **at the time
      the notification is sent**, since the camera entity is always passed for Supernotify's camera snooze. That's
      better than nothing, but it's not the event: the person or car may be long gone, or something else in view.
      Nothing in the notification says so yet. Saying so is planned in Supernotify, as "Image Notes" on its roadmap
    - and Supernotify raises a Home Assistant repair, saying which images failed and why, with a link to the
      camera's or zone's settings, to choose another *Image*. It goes once an image can be had again

Camera Auto Notify already avoids the commonest case itself, showing the snapshot until the animated preview is ready, and always for a camera Frigate doesn't record. See *Image* in [Settings](../configuration/settings.md).

## Entities

Each camera's entry has its entities on the camera's own device, such as Frigate's or ONVIF's, as Home Assistant's own
helpers put theirs, and has no device of its own. They're listed under the entry on Camera Auto Notify's page.

| Entity | | |
| --- | --- | --- |
| *Last notification* | sensor, device class *timestamp*, key `last_notification` | When the camera last notified what it saw, a review, plate, face or event, kept through a restart. An update of one already sent, such as its GenAI description, doesn't change it, nor does a notification of the camera's health |
| *Last analysis* | sensor, device class *timestamp*, key `last_analysis`, for a camera sent to an [analyzer](vision_analysis.md#analyzers) | When the analyzer, such as LLM Vision, last finished looking at what the camera saw, whether or not anything was notified by it, kept through a restart. See [Checking What an Analyzer Did](vision_analysis.md#checking-what-an-analyzer-did) |
| *Last notification snapshot* | camera, key `last_snapshot`, for a Frigate camera where chosen in its settings | Frigate's snapshot of the detection last notified |

An image processing entity has no device, so its entities are named by its entry, as *Openalpr Courtyard Last
notification*.
