# RFC 0016 - LLM Vision

| Raised | Status | Closed | Implementation |
|---|---|---|---|
| 2026-12-21 | Ready for Review |  |  |

## Summary

Use [LLM Vision](https://github.com/valentinfrlch/ha-llmvision) to describe what a camera saw, as soon as it's
installed with an AI provider, with no blueprint, automation or YAML. It can be switched on or off for everything
in one place.

LLM Vision is treated as a **processor**: Camera Auto Notify sends it what a source has seen, and notifies from what
comes back. That's a different thing from Frigate's GenAI, which runs inside Frigate whatever Camera Auto Notify
does, and which Camera Auto Notify only chooses whether to notify. So the two are separate settings, and a camera can
have both.

For an ONVIF camera, each event can be notified directly, sent to LLM Vision, which notifies only if what it sees is
worth it, or left alone. A line crossing that's a shadow then isn't notified, but one that's a person is.

Only the part of LLM Vision that's about notifications is used here. Its timeline, memory and other actions are left
to it.

How good LLM Vision is next to Frigate's GenAI, and how noisy an ONVIF camera's events are, are for the
[Source Report](rfc0017_source_report.md). That RFC reads what each did, rather than running both on every review.

## Motivation

LLM Vision's integration sets up an AI provider and offers actions, such as `llmvision.video_analyzer`, but sends
nothing by itself. Getting a notification means its *AI Event Summary* blueprint, with about 40 inputs: cameras, a
trigger state, motion sensors in the same order as the cameras, provider, model, prompt, file paths for snapshots,
notification devices, cooldowns and Android colours. That's the blueprint and YAML work Camera Auto Notify exists to
remove. It also knows nothing of Frigate's reviews, zones, severities or Supernotify.

The live install, on 2026-12-21, has LLM Vision 1.7.1 set up from the UI only, with one Google Gemini provider,
default model `gemini-3.1-flash-lite`, and no blueprint. Frigate's `review.genai` and `objects.genai` are on for all
five cameras, also on Gemini. The ONVIF cameras notify on tamper detection only, since their own motion and line
crossing events aren't trusted.

## Processors, not sources

Camera Auto Notify has two kinds of thing so far:

- **Sources**, which see things by themselves, and which it listens to: Frigate, anpr2mqtt, ONVIF, and Image
  Processing entities. An Image Processing integration, such as OpenALPR, has its own setting of which cameras it
  watches. Camera Auto Notify only listens to its entities
- **Frigate's GenAI**, which describes Frigate's reviews and objects inside Frigate, whether or not Camera Auto Notify
  is installed. Camera Auto Notify chooses which results to notify, by threat level and lateness

LLM Vision is neither. It does nothing until it's called, so Camera Auto Notify decides what it's sent, and it costs a
call to the provider each time. That makes it a third kind, a **processor**: something a source's event is sent to,
whose answer may update, replace or decide a notification.

Others will follow, such as Home Assistant's own `ai_task.generate_data` with a camera's image as an attachment, so
the design keeps what's LLM Vision's apart from what any processor does:

| Any processor | LLM Vision's |
|---------------|--------------|
| Which events are sent to it, the settings below | Finding its provider entries and default model |
| What it's asked: a title, description, threat level and whether anything happened | Its actions, `video_analyzer`, `stream_analyzer`, `image_analyzer` |
| What's done with the answer | Its `structure`, `store_in_timeline` and `use_memory` |

## Design

### Analyzers, each an entry

Once LLM Vision is installed, Camera Auto Notify adds two analyzers by itself, each an entry of its own, of a type
of its own: *LLM Vision Image Analysis*, an `image_analyzer`, which calls `image_analyzer` on a snapshot, and *LLM
Vision Video Analysis*, a `video_analyzer`, which calls `video_analyzer` on a Frigate review's clips, or
`stream_analyzer` on a few seconds of a camera's stream for a source with no clips. Choosing an analyzer chooses
whether the image or the clip is sent. Each analyzer's settings are LLM Vision's for it:

| Setting | Default | |
|---------|---------|-|
| *Provider* | The only one, or else the first | Any of LLM Vision's provider entries |
| *Model* | The provider's own default | Shown empty, meaning the provider's |
| *Image width* | 1280 | `target_width`, fewer tokens than LLM Vision's 3840 |
| *Frames* | 3 | `max_frames`, the video analyzer only |
| *Clip length* | 5 seconds | `duration` of `stream_analyzer`, the video analyzer only |
| *Keep in LLM Vision's timeline* | On | `store_in_timeline`, so LLM Vision's own calendar and timeline card show what was described |
| *Use LLM Vision's memory* | On where it's set up | `use_memory` |
| *Prompt* | Camera Auto Notify's own, translated | In an *Advanced* section |

They're added without asking, an analyzer sending nothing until a camera does, unless *Find automatically* is off in
*Advanced - LLM Vision* in *Global Settings*. A deleted one is added again, so one is stopped by disabling its entry.
Up to 1.4.0-beta8, *Global Settings* had an *LLM Vision* section, with *Use LLM Vision*, *Provider*, *Model*,
*Frames* and *Image width*: the analyzers start from them, and *Use LLM Vision* off is *Find automatically* off,
until Global Settings is saved again. This starts the analyzers of the [Roadmap](../../help/roadmap.md), with one of
each kind for LLM Vision, so far.

### Frigate cameras and zones

The *GenAI* section, now *Advanced - Frigate GenAI*, below it, keeps only what's Frigate's own. A *Vision Analysis*
section comes first, rather than one named for LLM Vision, since LLM Vision is one of several such services, and the
marketplace for them changes fast:

| Setting | Default | |
|---------|---------|-|
| *Analyzer* | The video analyzer | Of the analyzers set up, by their entries, stored as `vision_analyzer`. Its kind chooses whether the camera's image, as the review starts, or the review's clip, once it ends, is sent. A service's name, as 1.4.0-beta8 stored it, counts as none chosen |
| *Analysis* | *Notify first, then send the analysis* | *No analysis*, *Wait for analysis*, *Notify first, then send the analysis*. Waiting, the first notification is held for the answer, at most *Wait for analysis*, then sent as the analyzer says, or not at all where it says nothing happened. Late, failing or below the lowest threat level, it's sent as it is, the answer an update when it comes. 1.4.0-beta8's *Analyse the image, then notify* and *Analyse the clip, then notify* are read as *Wait for analysis*, by the image or the video analyzer where none is chosen. See [Vision Analysis](../../usage/vision_analysis.md) |
| *Send* | Alerts, where Frigate's summaries aren't used for the camera or *Wait for analysis* is chosen, otherwise nothing | *Alerts*, *Alerts and detections*. *Nothing* is now *No analysis*, and a stored *Nothing* is still honoured |
| *Wait for analysis* | 15 seconds | How long the first notification waits for an analysis before it |
| *Use Frigate GenAI reviews* | On | *Review summaries*, moved from the *GenAI* section and stored as `summaries`, as before: whether Frigate's review summaries are used, where Frigate makes them. Frigate still makes them: this only chooses whether they're used. Off, *Automatic* sends alerts to the analyzer, as for a camera without Frigate's GenAI. Object descriptions stay in *Advanced - Frigate GenAI* |
| *Lowest threat level*, and the priority of each threat level | 0, then `medium`, `high`, `critical` | Moved from the *GenAI* section, since they apply to what Frigate's GenAI and the service each say |
| *Image shown* | As *Global Settings* | The *GenAI image* moved from the *GenAI* section, the picture notified, not what's sent. Its default in *Global Settings* moved too, from *Frigate GenAI*, now *Frigate GenAI Periodic Report*, to a *Vision Analysis* section of its own |

An analyzer chosen and since removed sends nothing, rather than falling back to another, which might cost more or
send the images elsewhere. The settings stay as they were stored, `llmvision_send` among them, so the betas need no
migration.

What's done with an answer that comes late, *Say how long ago after*, *Late after*, *Late priority* and *Late
scenarios* from [RFC 0013](rfc0013_genai_lateness.md), is in a *Late Analysis Handling* section of its own, shown with either
*Frigate GenAI* or a service, since it applies to both. Frigate's GenAI is vision analysis too, so *Vision Analysis*
is shown for a camera with it on even with no service, for its threat priorities and image, leaving *Advanced - Frigate
GenAI* with only what's Frigate's: which of its summaries and descriptions are notified, and how long they're waited for.

With no Frigate GenAI, installing LLM Vision with a provider is all it takes to get descriptions. With Frigate's
GenAI on, nothing changes until the user chooses to send reviews to LLM Vision as well.

A review is sent once it ends, if the camera's settings notify it at a severity sent, after cooldown and rules. So a
review that isn't notified costs nothing. It goes to `video_analyzer` with the review's `detections` as `event_id`,
and LLM Vision fetches each clip through the Frigate integration's notification proxy.

**Both on the same camera.** Frigate's summary and LLM Vision's answer each update the notification as they come,
on the same tag, as a Frigate summary does now:

- the text is the latest to come, so neither waits for the other
- the priority is the highest threat level either gave, never lowered by the second
- the facts passed to Supernotify say which said what, `genai: frigate` or `genai: llmvision`, so a scenario can
  choose between them ([Pass the Facts On](../design_principles.md#pass-the-facts-on))

### ONVIF cameras

Not every event is worth sending to a model. A doorbell button, a digital input or a storage failure is already
exactly what it is, while motion and line crossing are where a camera's own detection is noisy. So each event can
be:

| Choice | What happens |
|--------|--------------|
| *Notify* | As now: notified as the camera reports it |
| *Send to LLM Vision* | Not notified by itself. A snapshot of the camera is sent to LLM Vision as the event starts, and a notification is sent only if LLM Vision says something happened, at or above the *Lowest threat level*, with its title and description |
| Neither | Ignored |

The settings form keeps the *Events* list as it is, for *Notify*, and adds a second list, *Send to LLM Vision*,
shown only while LLM Vision is on. An event can be in one list or the other, not both. The second list leaves out
kinds where a model can't add anything: digital input, relay, storage failure and recording.

For the same camera in Frigate, choosing what Frigate can't see stays the advice, as now. *Send to LLM Vision* is
mostly for a camera only in ONVIF, or for an event of a kind Frigate doesn't track.

The quiet period applies before the call, so a camera reporting motion every few seconds is sent at most once a
period. It's 60 seconds by default, and every kind of motion counts as one.

**The same options, for ONVIF and anpr2mqtt too.** Events in the second list, and anpr2mqtt's chosen events, have
the same *Analyzer*, *Analysis* and *Wait for analysis* as a Frigate camera
([Vision Analysis](../../usage/vision_analysis.md)). Neither source has recordings, so a video analyzer sends
*Clip length* seconds, 5 to begin with, of the camera's stream, by `stream_analyzer`. Both begin with the image
analyzer, ONVIF waiting for it, as it did, and anpr2mqtt notifying first, as it did. Both fall back to the event as
it is, where the analyzer is late, fails or is disabled, so an ONVIF event is no longer lost to a failing provider.
Where the analyzer says nothing happened, an ONVIF event isn't notified, and an anpr2mqtt one is, as it is, since
anpr2mqtt has already found something. One helper, `vision.async_run_flow`, runs the three for both, and
`vision.analysis` makes what's sent by the analyzer's kind.

### anpr2mqtt

anpr2mqtt already has an image and a structured answer, a plate or a face, but not what's going on around it: a
delivery van, someone walking up to the door, or a face covered. So its events can be sent too, for a description
of the scene, not to read the plate or the face again.

Each anpr2mqtt entry is one event of one camera, a plate or a face, so the choice is the camera's: an *LLM Vision*
section, collapsed, in each of the camera's entries, listing its events added here, and saved in one, the same in
the others. As each chosen event is notified, its images go to `image_analyzer`, its own first, such as the face,
then the rest, such as the whole scene, or for a plate, anpr2mqtt's plate image. The notification is updated on its
own tag with what LLM Vision says happened, its priority raised by the threat level, never lowered, and left as it
was when `activity` is false: anpr2mqtt has already said something happened. For a plate, the description goes
before the plate's history, and only through Supernotify, as phones without it are sent no tag to update by.

### Image processing

Image processing entities already have an image and a structured answer, a plate or a face, so nothing is sent to
LLM Vision from them here.

### What's asked

Always `response_format: json`, with this schema, the same for every source:

```json
{
  "type": "object",
  "properties": {
    "activity": {"type": "boolean", "description": "Whether anything happened worth telling someone about"},
    "title": {"type": "string", "description": "A few words, such as 'Courier at the door'"},
    "description": {"type": "string", "description": "One or two sentences of what happened"},
    "threat_level": {"type": "integer", "enum": [0, 1, 2], "description": "0 normal, 1 suspicious, 2 critical"}
  },
  "required": ["activity", "title", "description", "threat_level"],
  "additionalProperties": false
}
```

The threat levels mean what Frigate's `potential_threat_level` means, so the threat priorities, and the late
priority and scenarios of [RFC 0013](rfc0013_genai_lateness.md), apply as they are. `activity` is what an ONVIF event
sent to LLM Vision is notified on. For a Frigate review, which is already notified, it's ignored. The prompt gives
the camera's name, the event or the review's zones and objects, the time of day, and Home Assistant's language, so
the description comes back translated. An answer that isn't valid JSON, or lacks a field, is a failure, not guessed
at. A failure leaves the notification as it was, and an ONVIF event sent to LLM Vision isn't notified.

Every provider LLM Vision has supports `structure`: OpenAI, Azure OpenAI, Anthropic, Google, Groq, Mistral, LocalAI,
Ollama and AWS Bedrock.

### Into the notification

- **Image**: the camera's *GenAI image* applies, with one more choice, *LLM Vision's key frame*, the frame most of
  what was described is in, which LLM Vision returns
- **Late**: measured from when the review or event ended, as for Frigate's
- **Recorded**: each call's time, result and error, for the [Source Report](rfc0017_source_report.md)

### Failures and costs

- A failed call is logged and kept for the report. One that failed for the provider being busy or rate limited, a
  503 or 429, is tried once more after 45 seconds. LLM Vision passes on only the provider's message, not its status,
  so that's told by the wording, such as Gemini's *high demand* and *resource has been exhausted*. On the live
  install on 2026-12-21, the postman's review was lost to a 503 that both Frigate's GenAI and LLM Vision hit within
  10 seconds of each other, when Gemini's errors that day came in short spikes.
- A provider failing more than half its calls in an hour raises a repair issue, cleared once it recovers.
- Frigate and LLM Vision on the same provider account share its quota, which the docs should say. The live
  install's Gemini 503s in [RFC 0013](rfc0013_genai_lateness.md) would hit both.
- Alerts only, the quiet period, and disabling an analyzer are the ways to keep costs down.

### LLM Vision's own blueprint

An automation from LLM Vision's blueprint, by its `source_url`, that names a camera sent to LLM Vision here, raises
a repair issue saying it'll be notified twice, with a link to the automation.

### Where it goes

- `processors.py`: what any processor is asked, and what's done with the answer
- `llmvision.py`: finding providers, calling its actions, reading the answer
- `tracker.py`: an LLM Vision answer as a decision alongside Frigate's summaries
- `onvif.py`: *Send to LLM Vision* events, and notifying on `activity`
- `vision.py`: the analyzers, which are set up, which a camera sends to, and what's sent by their kind
- `discovery.py`: LLM Vision's two analyzers, added once it's found
- `config_flow.py`: each analyzer's settings, *Global Settings*' *Advanced - LLM Vision* section, a Frigate camera's
  and zone's *Vision Analysis* and *Late Analysis Handling* sections, and an ONVIF camera's second list, in its own
  *Vision Analysis* section
- `manifest.json`: `llmvision` in `after_dependencies`, so it's set up first where installed, but not needed

## Built so far

| Built | Not yet |
|-------|---------|
| LLM Vision's image and video analyzers, each an entry with its *Provider*, *Model* and *Image width*, and the video analyzer's *Frames* and *Clip length* | *Keep in LLM Vision's timeline* and *Use LLM Vision's memory* as settings. The timeline is always on, memory off |
| *Analyzer*, *Analysis* and *Send* for Frigate cameras and zones, in *Vision Analysis*, *Automatic* by Frigate's GenAI | The custom prompt, and more than one analyzer of a kind |
| *Late Analysis Handling* for LLM Vision's answers as for Frigate's GenAI | Any service but LLM Vision, and adding one of your own: see the [Roadmap](../../help/roadmap.md) |
| ONVIF's second list, notified on `activity`, in its own collapsed section | *LLM Vision's key frame* as an image |
| anpr2mqtt's plates and other events, chosen for the camera, updating their notifications | Image processing entities |
| The JSON schema, the answer as a summary on the same tag | The `genai` fact for Supernotify, and keeping the higher threat level when both answer |
| One retry when the provider is busy or rate limited | The repair issue for a failing provider, and for LLM Vision's blueprint on the same camera |

## Findings on the live install

From the first afternoon on the live install, 2026-12-21, with Frigate's GenAI on Gemini's free tier.

- **A busy provider loses both.** The postman's driveway alert at 14:13 got nothing: Frigate's GenAI and LLM Vision
  both had Gemini's 503 *high demand*, 9 seconds apart. Gemini's errors that day came in short spikes, 503s, a
  timeout and a 429, which is why a busy or rate limited call is now tried once more after 45 seconds. LLM Vision
  was then moved to an Anthropic provider, `claude-haiku-4-5`, leaving Frigate on Gemini.
- **Quick, for a snapshot.** A call by hand on the front camera's snapshot answered in 2.1 seconds, with
  `activity` false and an accurate description of an empty garden, so a cell motion event like it wouldn't have been
  notified.
- **Soon after the review, for a clip.** On a walk down the driveway, Frigate's review ended at 15:14:06, but its
  `end` message only comes after the review's cutoff, about 40 seconds for alerts here. LLM Vision was called as it
  came, at 15:14:43, and its description was notified 6 seconds later, 8 seconds before Frigate's own summary. Each
  updated the same notification, Frigate's last, so last.
- **Less accurate, with three small frames.** LLM Vision said *"A person wearing a red hat and dark hoodie jogged
  down the driveway"*. Frigate's GenAI said *"An unidentified person walks into the driveway, briefly uses a
  long-handled tool to scrape the ground, and then leaves"*. They were dragging a log with an orange handled
  hookaroonie, and definitely not jogging. LLM Vision had three frames at 1280 pixels from a small model, so
  *Frames* and *Image width* became settings, to try more of each, and a larger model, one at a time.
- **Nothing to describe, unless something's looking.** A walk past the front and courtyard gave nothing at all:
  Frigate's motion detection on the courtyard is off while the alarm is disarmed, on purpose, and neither camera's
  own ONVIF event chosen fired. Only sources that see something can send it on.

## Same camera, several entries

The driveway camera has three entries here, one each for Frigate, anpr2mqtt and ONVIF, each with its own targets,
priorities and now LLM Vision settings. Each is linked to the others only by name or area, at notification time.
That was already awkward, and is more so with LLM Vision: should an ONVIF line crossing sent to LLM Vision use
Frigate's clip, and be held back if Frigate already notified it? That's for an RFC of its own, on one entry per
camera with a subentry for each source, which Home Assistant's config subentries may now allow. Until then, this
RFC keeps each entry's settings its own.

## Questions

1. **Frigate clips**: `video_analyzer` takes Frigate events, so a review of three objects is three clips. That could
   be up to 9 frames, or 3 picked across all three. Which works better needs trying on the live install.
2. **More than one Frigate server**: the notification proxy URL LLM Vision uses has no client id, so only the first
   server's clips can be fetched. Others would need `video_file` with their own URL, or a change to LLM Vision.
3. **ONVIF snapshot or a few seconds**: a snapshot by `image_analyzer`, taken as the event starts, is cheapest and
   soonest. `stream_analyzer`, for a few seconds, sees movement better but is later. A snapshot may be the default,
   with a choice.
4. **The default for a camera with Frigate GenAI**: *Nothing*, so installing LLM Vision changes nothing that
   already works. The alternative is *Alerts*, so that it's tried at once.
5. **Memory by default**: memory adds images to every call, which costs more. On where it's set up seems right.

## Left out

- **A *Compare* mode**, running both on every review: the [Source Report](rfc0017_source_report.md) compares what
  each did, without paying twice
- **Asking LLM Vision about past events**, its timeline and memory: its own
- **Faces and plates read by LLM Vision**: anpr2mqtt and Frigate already give them, structured. LLM Vision only
  describes the scene around them
- **Frigate's own GenAI providers**, set up from here: Frigate's config is Frigate's
- **One visit described as a whole**: [RFC 0008](rfc0008_visits.md)'s
