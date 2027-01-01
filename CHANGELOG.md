# Unreleased
## 📝 Other changes
- Now named *Camera AutoNotify*, as [Appliance AutoNotify](https://appliance-autonotify.rhizomatics.org.uk) is, rather than *Camera Auto Notify*. Nothing to change: entities, settings and actions keep their names

# 1.5.0
## 🐞 Fixes
- **Keep clip keeps the clip**
  - It exports the recording around the review, 10 seconds either side, which Frigate keeps until it's deleted there. Until now it asked Frigate to retain the event, which since Frigate 0.15 has kept only its snapshot, and which Frigate 0.19 removes, so the button would have done nothing
  - Tapped while the review is still going on, it's exported once it's over, so the clip isn't cut short
  - It works for an object notified by itself, before any review of it
  - *Export recording* did the same, so is now part of it. Where that was chosen, *Keep clip* is instead, and buttons on notifications already sent still work
  - Offered only where the camera records
## ✨ Enhancements
- **What changed during a review**, with Frigate 0.19 or later and state classification: a gate that opened as someone came through it is said as *Gate: now open, was closed* under the headline, rather than only *Gate: open*. See [What Frigate Knows](usage/how_it_works.md#what-frigate-knows)
- **Told when a camera isn't being recorded**, though Frigate still has video from it, such as when only its recording stream has stalled, and again once it's recorded. Part of each camera's *Notify when offline*, so on unless that's off. With Frigate 0.19 or later, its low quality *sub stream* recording is checked too. See [Recording](usage/health.md#recording)
# 1.4.0
## ✨ Enhancements
- **Simplified Config**
- The configuration page is now much more compact and less confusing, and now parallel devices are no longer created for cameras (the tracking entities are now attached to the original camera device entry).
- **ONVIF cameras**
  - ONVIF support added for event notification. Since ONVIF cameras are often more noisy in what they report without something like Frigate, Shinobi, LLM Vision etc the events are left unselected
  - Each is offered as *Discovered*, like the other sources. Turn *Find automatically* off in *Advanced - ONVIF* in *Global Settings* to not be offered them
  - Notified by the events a camera reports itself, such as motion, a person, a line crossed or tampering, through Home Assistant's ONVIF integration, with the camera's image
  - Each has its own priority, quiet period, Supernotify scenarios and targets, and is notified when offline
  - The camera whose image is shown is filled in with the one found automatically, the same camera in Frigate or else the ONVIF camera's own, and can be changed there
- **LLM Vision** (early access, feedback wanted)
  - With [LLM Vision](https://github.com/valentinfrlch/ha-llmvision) installed and an AI provider added, no blueprint needed
  - Frigate reviews sent to it once they end, alerts by default where Frigate's own GenAI makes no summaries, and each notification updated with what it says, as for a Frigate GenAI summary
  - ONVIF events can be sent to it instead of being notified, and are notified only when it says something happened. They're chosen in a *Vision Analysis* section of the ONVIF camera's settings, collapsed until opened
  - anpr2mqtt's plates and other events, such as a face, can have their notifications described by it, with the scene around the plate or face, chosen for each camera in a *Vision Analysis* section of its entries
  - **Analyzers**: LLM Vision's two, *LLM Vision Image Analysis* and *LLM Vision Video Analysis*, are added by themselves once it's installed, each an entry of its own with its *Provider*, *Model* and *Image width*, and for the video analyzer *Frames* and *Clip length*. They start from the *LLM Vision* settings that were in *Global Settings* until 1.4.0-beta8, where only *Find automatically*, in *Advanced - LLM Vision*, is left. Disable one to stop using it. Cameras already set up use them as soon as they're added, with no restart. See [Analyzers](usage/vision_analysis.md#analyzers)
  - **Vision Analysis** in each camera's settings, for any analysis, Frigate's GenAI's or an analyzer's: the *Analyzer*, whose kind chooses whether the image or the clip is analysed, and *Analysis*, for Frigate, ONVIF and anpr2mqtt alike: *No analysis*, *Wait for analysis*, or *Notify first, then send the analysis*. Waiting, the notification waits at most *Wait for analysis*, then is sent as it is if the analyzer is late or fails, so nothing is lost to it. ONVIF and anpr2mqtt's clip is *Clip length* seconds of the camera's stream. 1.4.0-beta8's *Analyse the image* and *Analyse the clip, then notify* carry on as *Wait for analysis* by the image or video analyzer. See [Vision Analysis](usage/vision_analysis.md)
  - The threat level priorities, lowest threat level, the image shown and *Use Frigate GenAI reviews* are in *Vision Analysis*, what's done when an analysis is late in *Late Analysis Handling*, Frigate's own *Notify from* and *Wait for a review* in *Advanced - Frigate*, and what's only Frigate's GenAI's in *Advanced - Frigate GenAI*, at the bottom. The default image is in *Vision Analysis* in *Global Settings*
  - Every field of the settings forms has a description of its own
- **anpr2mqtt** has a usage page of its own, [anpr2mqtt](usage/anpr2mqtt.md), with its plate settings, other events and LLM Vision, moved from *Vehicles*
  - Tried once more after 45 seconds when the AI provider is busy or rate limited, such as Gemini's 503 *high demand* and 429 *resource exhausted*
  - *Frames* and *Image width* in its analyzers' settings, for how much of a review's clips it sees
  - See [LLM Vision](usage/llm_vision.md) and [RFC 0016](developer/rfcs/rfc0016_llm_vision.md)
  - See [ONVIF Cameras](usage/onvif.md)
- **Last notification** sensor for each camera, zone, anpr2mqtt camera or event, image processing entity and ONVIF camera: when it last notified what it saw, for a dashboard or an automation, and so each entry is listed with its entities on Camera Auto Notify's page. Its history shows the notification action as the cause of each change. See [Entities](usage/how_it_works.md#entities)
- **Last analysis** sensor for each camera sent to an analyzer, such as LLM Vision: when it last looked at what the camera saw, with whether it described it, saw nothing happen, or failed, the title and threat level it gave, and how long it took. Each call to an analyzer is tied to its notification by Home Assistant's context. See [Checking What an Analyzer Did](usage/vision_analysis.md#checking-what-an-analyzer-did)
- **Where a notification came from**
  - with Supernotify v2.22.0 or later, each notification says where it came from, as Supernotify's `source`
  - Provides the integration Camera Auto Notify, the camera
  - Additionally for Frigate the review, or the object for a description or an object not yet reviewed, or the object a plate was read from,
  - And for anpr2mqtt 1.5.0 or later, its own id for the sighting or event.
  - Source info is available for scenario conditions and kept in Supernotify's archive
  - Available via `enquire_archive` and Assist, so a notification can be traced back to Frigate, or use [Supernotify Cards](https://github.com/lollox80/supernotify-cards) for a dashboard view
  - See [How it Works](usage/how_it_works.md)
## 📝 Other changes
- Titles say where an entry is from after a dash, *Driveway - Frigate*, *Driveway - ONVIF*, *Driveway - Image processing* or *plate driveway - anpr2mqtt*, as Appliance AutoNotify titles its appliances, rather than in brackets. Titles with it in brackets, as *Driveway (Frigate)*, are changed to match, and anpr2mqtt's, which had their device to say so, have it added unless they say anpr2mqtt already
- No device of Camera Auto Notify's beside each camera's own, as there was from Home Assistant 2026.8: the *Last notification snapshot* camera is on the camera's own device, keeping its entity id, as Home Assistant's own helpers put theirs. The device made by earlier betas is removed
- *Add camera* on Camera Auto Notify's page, which said *Add service*, lists every camera found and not yet added, from Frigate, anpr2mqtt, image processing and ONVIF, an ignored one too. It was only for ONVIF cameras once Global Settings was set up
- Tested with Home Assistant 2026.12.3
## 🐞 Fixes
- Frigate cameras and zones, and image processing entities, added before 1.0.0 are now titled as *Driveway - Frigate*, as later ones are, so a camera's Frigate, ONVIF and anpr2mqtt entries can be told apart. Notifications still say just *Driveway*. A title changed by hand since isn't changed again
- A GenAI description or summary whose priority a rule chose, such as *HIGH RISK* at `high`, now sounds at that priority with *Sound only the first* on.
  - It was sent silently at `low` whenever the rule's priority was no higher than the review's own, as for *HIGH RISK* at `high` on an alert, which is `high` already
- Speed is said only for a vehicle, a car, motorcycle, bus, truck or van, not for a person or animal walking through a speed zone ([#69](https://github.com/rhizomatics/camera_autonotify/issues/69))
- *Frigate is back* and *camera is back* are now sent after Home Assistant restarts, or the settings are saved, while Frigate or a camera is down, what's down being remembered, and at `medium` priority rather than `low`, so they sound rather than silently replacing the failure's notification ([#67](https://github.com/rhizomatics/camera_autonotify/issues/67))
- A health check's first retry is now after 30 seconds rather than 10, so a failure is notified about 3½ minutes after it starts rather than about a minute, long enough for Frigate to restart. Global settings saved with *First retry after* at 10 seconds keep it ([#67](https://github.com/rhizomatics/camera_autonotify/issues/67))

# 1.3.0
## ✨ Enhancements
- **Plate image**: with Supernotify v2.20.0 or later, e-mail has a close-up of an unknown plate Frigate is less sure of than *Plate image below*, in the *Vehicles* section of *Global Settings*, 95% to begin with, after the snapshot, so the read can be checked. Needs a Frigate model with `license_plate` as an attribute, such as Frigate+'s. Phones show only the snapshot, as before. See [How it Works](usage/vehicles.md#how-it-works)

# 1.2.2
## 🐞 Fixes
- A plate seen only once or a few times before is no longer said to be *At an unusual time* whenever it's seen again, as its earliest and latest times were the same or close together. A usual time of day is judged once it's been seen 5 times
- Health notifications call a Frigate server *Frigate*, where its Frigate entry is titled by its address, as the Frigate integration titles it, with the address in brackets in writing only, and a camera by its name without *(Frigate)*. Spoken by a voice assistant, they say how long, such as *over 5 minutes*, rather than a clock time, and never the address

# 1.2.1
## 📝 Other changes
- Everything found, Frigate's cameras and zones, anpr2mqtt's cameras and events, and image processing entities, is offered as *Discovered*, to add or ignore, as Home Assistant does for any device found, rather than set up without asking. Each source has *Find automatically* and *Set up without asking* in its own *Advanced* section of Global Settings. An install that had *Set up cameras automatically* on keeps setting up Frigate's cameras and image processing entities without asking until Global Settings is next saved
- Global Settings simplified: *Advanced - Frigate* with finding cameras and zones, *Object names* and *Speed unit*, *Frigate GenAI* with the *GenAI image* and the periodic report, *Advanced - anpr2mqtt* in place of *Import from anpr2mqtt*, and *Advanced - Image Processing*. The first setup screen only says what's found

# 1.2.0
## ✨ Enhancements
- **Home Assistant quality scale: Platinum** (self-assessed). An entry whose Frigate server, or anpr2mqtt entity, has been removed is now a repair rather than retrying forever, the plate actions say when Global Settings are missing, the Last notification snapshot camera is unavailable while Frigate is, with a [Troubleshooting](help/troubleshooting.md) section, icons for the actions, and strict typing
- **anpr2mqtt's other events**, such as a face or a scene change, from anpr2mqtt 1.4.0, each found and set up as a source of its own, notified as *Face at Front* with the event's image, and its own priority, quiet period and Supernotify scenarios ([#45](https://github.com/rhizomatics/camera_autonotify/issues/45)). See [Other Events](usage/anpr2mqtt.md#other-events)

# 1.1.0
## ✨ Enhancements
- **Slow Frigate Reviews**
  - Occasionally Frigate may delay the `review` message for 10s of seconds after the initial `event` is posted. Auto Notify can now use both, and will use the event if there's more than a configurable delay for the review
  - An object Frigate hasn't reviewed yet is notified as soon as it's in a zone, such as a car that stops as it comes into view, which Frigate leaves out of reviews until it moves, and the review takes over the notification when it comes. - *Notify from*, in a camera's or zone's new *Advanced* settings, can be set to *Reviews only*, as the Frigate blueprint does, to switch off this behaviour.
  - See [Objects Not Yet Reviewed](usage/how_it_works.md#objects-not-yet-reviewed)
- **Late GenAI**
  - Frigate's GenAI summaries and descriptions come a minute or two after what they describe has ended, and now and then more, which can read as though it's happening now. Once they're late enough, they start with how long ago, such as *Ended 3 minutes ago*
  - Late ones can be given a priority of their own, or not sent, and Supernotify scenarios, so whether a late one is heard can depend on who's home or the alarm. See [When GenAI Is Late](usage/genai.md#when-genai-is-late)

# 1.0.1
## 🐞 Fixes
- With Supernotify v2.19.0 or later, each image is also tried at Home Assistant's own address, after the one a phone uses, so e-mail and the other deliveries Supernotify fetches the image for still get it, and no repair is raised, where Home Assistant can't reach itself at its external address, such as without hairpin NAT
- An anpr2mqtt sighting's headline names the vehicle by its category, where there's no description, or else as its vehicle register names it, by fields chosen for each register, colour and make for the DVLA, such as *Red Peugeot at Driveway*, or else as *Unknown vehicle JX123YYZ at Driveway*, rather than the bare plate
- Frigate's *on demand* recording, started by hand from its UI, is no longer notified as *On demand detected*, nor GenAI's summary of it ([#34](https://github.com/rhizomatics/camera_autonotify/issues/34))
- The fact for a tracked object that has stopped says *Stopped* rather than *Not moving*, which contradicted the highest speed said before it, as in *8 mph - Not moving*

# 1.0.0
## ✨ Enhancements
### Vehicle Classification and Enrichment

Features from `anpr2mqtt` are now brought directly into this plugin, so classifying, tracking and looking up plates happens here, for any source of plates, and `anpr2mqtt` is no longer need for Frigate LPR enrichment (e.g. DVLA):

- **Vehicle Categories**, known or dangerous, by plates or regular expressions, with each plate's corrections, and *Ignore*
- Pre-defined **vehicle rules**, once there's a category: a priority and scenarios for known (`medium`), unknown and unreadable (`high`) and dangerous (`critical`) vehicles. A misread plate matching a dangerous one can raise a false `critical`
- Each plate's visit history, with each sighting's camera and source
  - Stored with salted hash, never the plate itself. Tracker can be switched on or off in Settings
  - Pruned daily with configurable maximum days
  - Provides counts of previous sightings, count by hour, new visits, the times of day it's usually seen
    - Further classified into:
      - *Daily visitor* (5 days of 7, each of the last two weeks)
      - *Weekly visitor* (each of the last two weeks)
      - *Occasional visitor* (every month back to its first sighting), or otherwise previously seen.
- **DVLA lookup** for UK plates
  - Cached, correcting a misread by the last plate confirmed on the same camera
  - The DVLA's API key kept as a credential, in the entry's data, never shown again or in diagnostics
  - Each DVLA call logged at info, with the plate partly redacted, the status code and any error the DVLA gives
  - *Test the key*, looking up `A123TST`, which should be answered with JSON and 200 or 404
  - `classify_plate`'s lookup has the status, any error, and whether cached, with when it was retrieved, or `skipped`
- Frigate's plates classified, looked up and said under the headline, with their sightings
- anpr2mqtt's sightings classified here instead of by anpr2mqtt, with *Use anpr2mqtt's own classification* off, in each anpr2mqtt source's settings
- **New Actions**
  - `classify_plate` - Apply all the same lookups and enrichments as carried out for notifications, so can be used in other automations, e.g. to look up DVLA data, or get sightings
  - `add_plate` - Add a plate to vehicle categories, with optional corrections
  - `remove_plate` - Remove plate from vehicle categories
  - `list_vehicle_categories` - all of the vehicle categories in one call
  - `reset_sightings` - clear the sightings data for one, or all objects
- **New Mobile Notification Actions**
  - A *Known vehicle* button on a notification of an unknown plate, with a description typed on the phone
- **Image processing** integrations, such as *OpenALPR*, as a source of their own, each plate or face they find in their own camera's images notified, by Home Assistant's `found_plate` and `detect_face` events, found and set up by itself by its device class. See [Image Processing](./usage/image_processing.md)
- A *Last notification snapshot* camera entity, an option of any camera, for a dashboard
- A `camera_autonotify_vehicle` event for each sighting, with OpenALPR's `plate`, `entity_id` and `confidence`, with *Fire vehicle events* on
- For `anpr2mqtt` users
  - Import anpr2mqtt dara by uploading an archive of its `config` and `data` folders, in *Global Settings* or as an anpr2mqtt source is set up, showing what was found before importing, and what was added after ([#27](https://github.com/rhizomatics/camera_autonotify/issues/27))
  - Switch on or off the server-side classifications and lookups, so this plugin can override
## 📝 Other changes
- Implemented next phase of [RFC0003](./developer/rfcs/rfc0003_anpr2mqtt.md)
- An anpr2mqtt source is always offered as discovered, and its setup asks about anpr2mqtt, not Frigate
- A Frigate camera or zone's entry titled with *(Frigate)* after its name, so the entries list shows where each is from, as an anpr2mqtt source's already does. Notifications and entities still say only the name
## 🐞 Fixes
- Spoken announcements, such as Alexa's, say only the headline, or with GenAI's summary or description after it, rather than reading out the facts under it, the speed and plate among them, like bullet points ([#26](https://github.com/rhizomatics/camera_autonotify/issues/26))
- A delivery company's logo from a Frigate+ model is said as its brand, such as *DPD* or *Royal Mail*, rather than *Dpd*, unless *Object names* names it otherwise, and isn't said again under the headline when it's already the object in it
- The facts under the headline are separated by a plain `-` rather than `·`
- anpr2mqtt's spoken message only adds the plate where the title is the vehicle's description, so an unknown vehicle's plate isn't said twice
- The buttons on a phone say what they do: *Keep clip*, *Mark reviewed*, *Submit to Frigate+* and *Export recording*, rather than *Keep*, *Seen*, *Frigate+* and *Export*
## 🌐 Translations
- All new functionality translated for Deutsch, English, Español, Français, हिन्दी, Italian, Português, Português (Brasil)
## 📚 Documentation
- Draft RFCs for [0010 - Unifi Protect](./developer/rfcs/rfc0010_unifi_protect.md), [0009 - Image Pipelines](./developer/rfcs/rfc0009_pipelines.md), [0008 - Visits](./developer/rfcs/rfc0008_visits.md), [0007 - Rich Emails](./developer/rfcs/rfc0007_rich_email.md) and [0006 - Frigate Config Health Report](./developer/rfcs/rfc0006_config_health_report.md)

# 0.11.1
## ✨ Enhancements
- Speeds are said in km/h or mph by *Speed unit* in *Global Settings*, automatically mph where roads are signed in it, by Home Assistant's country, such as the UK and US, or where its units aren't metric, rather than in whatever unit Frigate happens to use.
## 🐞 Fixes
- The linked camera choice for an anpr2mqtt config entry is now limited to the ones it could be, e.g. Frigate if that's the only other integration.
## 📚 Documentation
- How to switch off the Frigate camera's notification of a car that anpr2mqtt also notifies, to avoid duplicates
- [RFC0003 - ANPR2MQTT Integration](./developer/rfcs/rfc0003_anpr2mqtt.md) updated: Frigate's plates looked up with the DVLA directly, with other countries' registers to follow, and vehicles registered here, with categories, corrections, ignores, visit history and a *Known vehicle* button
- [RFC0005 - Rules](./developer/rfcs/rfc0005_rules.md) updated with rules for known, dangerous, unknown and ignored vehicles

# 0.11.0
## ✨ Enhancements
### Number Plates from anpr2mqtt, Early Access
[RFC0003 - ANPR2MQTT Integration](./developer/rfcs/rfc0003_anpr2mqtt.md) is built as far as notifying anpr2mqtt's plates by themselves, as **early access**: it works, but has had little use yet, so full documentation will follow, as may fixes and improvements.
- Each anpr2mqtt camera, from anpr2mqtt 1.3.0, found and set up like a Frigate camera, with or without Frigate
- A new plate notified as anpr2mqtt describes the vehicle, with the plate, the sightings before and the DVLA's details, not the same plate again in the same visit, nor a republished sighting
- Images that work away from home, by Frigate's notification proxy or anpr2mqtt's image entity
- A linked camera, found from anpr2mqtt's `linked_cameras`, its area or its name, or chosen
- A priority, or no notification, and Supernotify scenarios, for each kind of vehicle: dangerous, unknown, known and ignored
- anpr2mqtt going unavailable notified, and coming back
- Not yet: joining a plate to the Frigate review of the same car, nor anpr2mqtt's other kinds of detection, such as faces or lines crossed
### Supernotify Images
- With Supernotify v2.19.0 or later:
  - the animated preview goes with the camera's still image behind it, tried in turn, so in e-mail and the other deliveries Supernotify fetches the image for, a preview Frigate can't make is replaced by the still image of the event, rather than no picture
  - an image that can't be fetched at all raises a Home Assistant repair, saying which images failed and why, linking to the camera's or zone's settings to choose another *Image*
  - Supernotify also takes the camera's live view as a last resort, which isn't the event, as [When the Image Can't Be Fetched](./usage/how_it_works.md#when-the-image-cant-be-fetched) explains
- Earlier versions of Supernotify are sent the image as before
## 📚 Documentation
- [Migrating from Frigate Blueprint](./configuration/migrating.md) lists what's been added since, among the things the blueprint doesn't do
- The languages supported, each in its own name, at the top of the README

# 0.10.0
## ✨ Enhancements
[RFC0004 - Richer Frigate Integration](./developer/rfcs/rfc0004_richer_frigate.md) has been implemented.
### Mobile Actions
- Buttons on each notification on a phone, with Supernotify:
  - *Keep* the clip from Frigate's retention
  - Mark the review *Seen* in Frigate
  - Submit the snapshot to *Frigate+*
  - *Export* the recording around it.
- Chosen by *Actions* in *Global Settings*, keep, seen and Frigate+ to begin with, or by each camera or zone, and offered only where Frigate can do them: Frigate+ where it's set up and the camera saves snapshots, and only for a detection Frigate has a snapshot of, exporting where the camera records
### Enriched Message
- What Frigate knows of the review's objects beyond the review is said under the headline: the highest speed through a speed zone, a plate read that Frigate doesn't know, attributes such as a delivery company's logo, a face seen but not recognised, an object that has stopped, and the camera's state classifications, such as a gate open
### Autotracking Warning
- A warning in the settings of a camera that autotracks, or a zone on one, since its zones move with it
## 📚 Documentation
New design docs:
- [RFC0007 - Rich Email](./developer/rfcs/rfc0007_rich_email.md)
- [RFC0008 - Visits](./developer/rfcs/rfc0008_visits.md)
Updated design docs:
- [RFC0005 - Rules](./developer/rfcs/rfc0005_rules.md)

# 0.9.1
## ✨ Enhancements
- Smarter handling of when GIF option is available, e.g. not if camera has recording switched off, and not on first snapshot when not enough frames for Frigate to construct an animation.
- *GenAI image*, in *Global Settings*, is the picture shown with what Frigate's GenAI adds, a review summary or an object description, the animated GIF preview to begin with, as Frigate's own review shows. Each camera or zone can choose its own in its *GenAI* settings. Where the camera doesn't record, its own *Image* is shown instead
- *Image* is now the snapshot with the object's bounding box to begin with, rather than the whole snapshot. A camera or zone with *Image* already chosen keeps it
- A periodic report Frigate fails to write is asked for again, 3 times to begin with, a quarter of an hour apart, set by *Retries*. If it still fails, a notification says so, why as far as can be told, such as Frigate taking longer than the 60 seconds the Frigate integration waits, with links to Home Assistant's logs, the Frigate integration's diagnostics, and Frigate's GenAI troubleshooting

# 0.9.0
## ✨ Enhancements
- *Image* can also be an animated GIF preview of the event's first 20 seconds, made by Frigate from the camera's recordings. It has no bounding box or crop. The first notification shows the snapshot, before Frigate may have the frames for the preview, and updates switch to the preview, while a camera Frigate doesn't record always shows the snapshot
## 🌐 Translations
- Spanish, Portuguese (European and Brazilian) and Hindi translations
## 🐞 Fixes
- *Only when there's a concern* for periodic reports counts a review that began before the hours reported and went on into them, as Frigate's own report does, and no longer one still going on, which Frigate leaves out
- A periodic report of hours with nothing of concern, or no GenAI summaries at all, says so in Home Assistant's language, rather than sending Frigate's fixed English sentence
## 📚 Documentation
New design docs
- [RFC0006 Config Health](./developer/rfcs/rfc0006_config_health_report.md)

# 0.8.0
## ✨ Enhancements
- *Object names* in *Global Settings* gives any of Frigate's objects a name of its own in every notification, such as `car` as "Vehicle", or a translation
- *Image*, in each camera's or zone's settings, chooses the picture of each notification: the snapshot, as before, the snapshot with the object's bounding box, the snapshot cropped to the object, or the thumbnail. All still come through the Frigate integration's notification proxy
## 🌐 Translations
- The wording of every notification, the notes on the setup screens, and the reasons a camera waits to be set up are translatable, notifications following the language set for Home Assistant
- French, German and Italian translations
## 📚 Documentation
- New [Migrating from Frigate Blueprint](https://camera-autonotify.rhizomatics.org.uk/configuration/migrating/) page, with the steps, where each input of the blueprint's latest release is now, the defaults that differ, what isn't offered yet, and what's new
- New RFCs for improved Frigate integration, and text matching for priority setting, and start on design principles

# 0.7.2
## 🐞 Fixes
- *Only when there's a concern* for periodic reports no longer stops Frigate being asked for the report, only whether it's sent as a notification after being generated.
- *Global Settings* warns when saved if periodic reports are on with no deliveries chosen and Supernotify has no e-mail delivery, so they'd never be delivered. Saving again keeps the settings as they are.

# 0.7.1
## 📚 Documentation
- Correct wording on Frigate use of GenAI and token limits
- Include links to the Frigate GenAI troubleshooting FAQ and language selection
## 🐞 Fixes
- Only select 1 `email` delivery by default in Supernotify if there are several


# 0.7.0
## ✨ Enhancements
### GenAI Hourly/Daily Reports
- New option in *Global Settings* to send a report written by Frigate's GenAI of the reviews of the hours before, once a day, or every few hours. Defaults automatically to on where Frigate makes review summaries, and can be restricted to only send when GenAI saw something of concern in those hours. Requires Supernotify, and by default only sends via e-mail, though other deliveries can be chosen, e.g. Telegram.
## 🐞 Fixes
- A camera part way through its retries when its Frigate server stops answering starts them over once the server is back, rather than being notified as offline after fewer retries, with its time offline counted from before the server went down
## 📚 Documentation
- The health check, and keeping cameras switched off on purpose quiet, moved to a [Health Check](https://camera-autonotify.rhizomatics.org.uk/usage/health/) page of its own
- Added hints on using Supernotify's occupancy and alarm panel mode to control notification delivery, and using Auto Arm to manage alarm panels and Frigate profiles

# 0.6.0
## ✨ Enhancements
- *Powered by* for each camera, the PoE port, smart plug or schedule it's powered by, so it's only notified as offline while that's on, with *Time to start up*, 3 minutes, before it's checked once it comes on
## 📝 Other changes
- Integration categories in the manifest, *Security & safety: Cameras* and *Messaging & notifications*

# 0.5.0
## ✨ Enhancements
- Frigate health check, notifying when a Frigate server stops responding and again when it's back, checked once a period, with retries that back off exponentially before a failure is notified, set in *Global Settings*
- *Notify when offline* for each camera, notifying when Frigate has no video from it and again when it's back, timed as the health check, unless the camera is disabled in Frigate
- Both read from the stats the Frigate integration already polls, so they add nothing to Frigate's load
## 📝 Other changes
- *Automatic discovery* is now *Global Settings*, renamed as it's set up
## 📚 Documentation
- RFC0003 published for integrating [anpr2mqtt](https://anpr2mqtt.rhizomatics.org.uk)

# 0.4.0
## ✨ Enhancements
- Warning on the setup and settings screens when a Frigate server's notification proxy is off, or its links expire
- Snapshot and clip links name the Frigate server by its instance id when there's more than one server
- More real Frigate reviews as test fixtures
- Frigate's GenAI review summaries update the review's notification, with the priority of their threat level
- Frigate's GenAI object descriptions update the notification of the review they're part of, whichever comes first
- Rules, for any notification, to set its priority, silence it, apply Supernotify scenarios or remove text, by what its message says
# 📚 Documentation
- A docs page on GenAI notifications, with a suggested prompt and rules

# 0.3.1
## 📚 Documentation
- Web documentation site improvements
## 📝 Other changes
- Tests work now on older less compatible HA 2026.4 releases

# 0.3.0

First pre-release, for feedback.

## ✨ Enhancements
- Frigate cameras found and set up by themselves, or offered as discovered with automatic discovery off, each linked to its Frigate device
- Frigate zones as well, optionally
- The Frigate blueprint's filters and timing as settings: severity, objects, zones, every zone, zones in order, cooldown, initial delay, notify when over, delay when over, stop updates after, sound only the first, and recognised faces and plates
- Notifications through Supernotify with the snapshot, a tap to play the clip as HLS and a *View snapshot* button, each update of a review taking the place of the last, or a plain notification without Supernotify
- Supernotify targets, custom targets and deliveries per camera
- Diagnostics, with the reviews being followed
