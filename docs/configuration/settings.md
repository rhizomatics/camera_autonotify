---
icon: material/application-settings
description: All of the ways to tune Auto Notify if the automatic settings don't quite suit your needs
---
# Settings

## Settings

![Main Camera Settings](../assets/screenshots/camera_options.png){width=400}

Nothing needs changing for notifications to work. Each camera or zone on the integration's page has settings, all of them optional.

| Setting        | Default     | What it does                                                                         |
| -------------- | ----------- | ------------------------------------------------------------------------------------ |
| Severity       | Alerts      | Which of Frigate's reviews to notify. Alerts are what Frigate is set to treat as important, detections are everything else it tracks |
| Objects        | Any         | Only notify when one of these is seen or heard, chosen from the objects, audio and review labels in the camera's Frigate config, or typed in |
| Zones          | Anywhere    | Only notify when one of these zones is entered. Cameras only                         |
| Every zone     | Off         | Only notify once every zone chosen has been entered, rather than any of them         |
| Zones in order | Off         | Only notify when the zones chosen are entered in the order listed, such as from the gate to the door |
| Notify when offline | On     | Notify when Frigate has no video from the camera, and again when it's back. Cameras only. See [Health Check](../usage/health.md) |
| Powered by     | None        | What powers the camera, such as its PoE port or smart plug, or a schedule of when it's meant to be on. It isn't notified as offline while that's off. Cameras only. See [Cameras Switched Off on Purpose](../usage/health.md#cameras-switched-off-on-purpose) |
| Time to start up | 3 minutes | How long after *Powered by* comes on before the camera is checked, for it to start up |

| Section              | What it does                                                                           |
| -------------------- | -------------------------------------------------------------------------------------- |
| Timing               | *Cooldown*, 30 seconds, is the time after a notification before another is sent for something new, though updates of one already sent aren't held back. *Initial delay*, none, holds back the first notification for a better snapshot. *Notify when over*, off, sends one more once Frigate has finished, after *Delay when over*. *Stop updates after*, 10 minutes, ends the updates however long a review goes on. *Sound only the first*, on, has updates replace the first notification silently. *Notify recognised faces and plates*, on, sends an update when Frigate recognises a face or number plate |
| Vision Analysis      | Shown with Frigate's GenAI on for the camera, or once an analyzer is set up, so far [LLM Vision](../usage/llm_vision.md)'s. With an analyzer, *Analyzer* is the one reviews are sent to, which decides what's sent: an image analyzer, the camera's image as the review starts, or a video analyzer, the review's clip once Frigate ends it, the one used when none is chosen. Each analyzer's own settings, such as LLM Vision's provider and model, are in its own entry. *Analysis*, *Notify first, then send the analysis*, is whether the first notification waits for the analysis, *Wait for analysis*, is sent first and updated with it, or *No analysis*. *Send*, *Automatic*, is which reviews are sent. *Wait for analysis*, 15 seconds, is how long the first notification waits for an analysis before it, at most, then sent as it is. See [Vision Analysis](../usage/vision_analysis.md). *Use Frigate GenAI reviews*, on, shown where Frigate makes review summaries for the camera, chooses whether they're used. Frigate still makes them either way, and its provider still charges for them: to stop that, switch review GenAI off in Frigate's config. For what the analyzer or Frigate's GenAI adds, *Lowest threat level*, 0, leaves out what's below it, and the priority of each threat level is `medium`, `high` and `critical` to begin with, these shown where Frigate makes review summaries or there's an analyzer, since object descriptions have no threat level. *Image shown*, as in *Vision Analysis* in *Global Settings*, where it's the animated preview to begin with, is the picture notified with it, not what's sent to the AI. See [Frigate Cameras](../usage/llm_vision.md#frigate-cameras) |
| Late Analysis Handling | Shown with the *Vision Analysis* section, for what either adds long after what it describes ended. *Say how long ago after*, 2 minutes, *Late after*, 5 minutes, *Late priority*, as it is, and with Supernotify, *Late scenarios*. See [When GenAI Is Late](../usage/genai.md#when-genai-is-late) |
| Image and targets    | *Image*, the snapshot with the object's bounding box drawn on, is the picture shown in each notification: the snapshot, the snapshot with the bounding box, the snapshot cropped to the object, Frigate's smaller thumbnail, or an animated GIF preview of the first 20 seconds. The preview has no bounding box or crop, and is made from the camera's recordings, so the first notification shows the snapshot with its box until Frigate has the frames for it, and a camera that doesn't record always shows it. The *View snapshot* button always shows the whole snapshot. With Supernotify, *Targets* is the same choice of entities, devices, areas, floors and labels as any Supernotify notification, *Custom targets* is for those outside Home Assistant, such as e-mail addresses or phone numbers, and *Deliveries* limits notifications to those chosen. Leave them empty for Supernotify to choose. Without Supernotify, *Targets* is a choice of notify entities, and left empty means every phone with the Home Assistant app. *Actions as Global Settings*, on, gives the camera the *Actions* of *Global Settings*. Switch it off to choose the camera's own *Actions* instead, or none |
| Advanced - Frigate   | *Notify from*, *Reviews and events*, also uses Frigate's events, the objects it tracks, to notify an object Frigate hasn't reviewed yet, as soon as it's in a zone, since Frigate leaves an object out of reviews until it has moved, so a car that stops as it comes into view can wait minutes for one. The review takes over its notification when it comes. *Reviews only* waits for the review, as the Frigate blueprint does. *Wait for a review*, 2 seconds, is how long an object waits for its review before it's notified by itself. See [Objects Not Yet Reviewed](../usage/how_it_works.md#objects-not-yet-reviewed) |
| Advanced - Frigate GenAI | Shown once Frigate has review summaries or object descriptions on for the camera. *Object descriptions*, on, and *Descriptions without a review*, off, choose which descriptions are notified. *Wait for GenAI*, 2 minutes, is how long an ended review is kept for what GenAI adds. See [GenAI Notifications](../usage/genai.md) |

![Camera Image Options](../assets/screenshots/camera_image_options.png){width=400}

## Object Names

*Object names*, in *Advanced - Frigate* in *Global Settings*, gives any of Frigate's objects a name of its own in every notification, such as `car` as "Vehicle", or a translation into your own language. Objects given the same name are said once, and objects not named keep Frigate's name. See [Object Names](migrating.md#object-names).


## Zones

Frigate gives each of its zones a device too. Turn on *Find zones too* in *Advanced - Frigate* in *Global Settings* and each zone is found like a camera, for notifications about that zone alone. A zone in the view of more than one camera, such as a drive seen from the gate and from the house, notifies for reviews from any of them. It's off by default, since a zone is mostly covered by its camera's own notifications, and a camera's settings can already limit it to some of its zones.

## The Camera's Device

From Home Assistant 2026.8, each camera or zone gets a device of its own, sharing the identifiers of the device Frigate gave it, so each shows the other under *Linked devices*, and Camera Auto Notify shows as one more integration on that device. Earlier releases go without it, and notifications are the same either way.
