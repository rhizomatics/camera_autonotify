---
icon: material/eye-outline
description: LLM Vision describing what cameras see with its AI provider, for Frigate reviews, ONVIF events and anpr2mqtt's plates and faces, switched on or off in one place, with no blueprint.
---
# LLM Vision

!!! info "Early access"

    A basic set of working features, from [RFC 0016](../developer/rfcs/rfc0016_llm_vision.md), to use and to shape.
    Feedback is wanted: how well its descriptions match what happened, which settings are missing, and how it compares
    with Frigate's GenAI on your cameras. Tell us in an
    [issue](https://github.com/rhizomatics/camera_autonotify/issues). Its settings may still change.

[LLM Vision](https://github.com/valentinfrlch/ha-llmvision) sends camera footage to an AI provider of your choice,
such as Google Gemini, OpenAI, Anthropic or a local Ollama, and says what it sees. On its own it needs a blueprint or
automations to notify anything. With Camera Auto Notify, installing it and adding a provider is all it takes.

Camera Auto Notify uses it as a **processor**: it sends LLM Vision what a camera has seen, for notifications it's
already sending, and uses the answer. Frigate's own GenAI is different: it runs inside Frigate whatever Camera Auto
Notify does, and Camera Auto Notify only chooses whether to notify what it says. So the two are set separately, and a
camera can use both.

Each answer is asked for in a fixed shape: a title, a description, whether anything happened, and a threat level of
0 normal, 1 suspicious or 2 critical, as Frigate's GenAI gives. So priorities come from the threat level, never from
the wording. Each is also kept in LLM Vision's own timeline.

## Setting Up

1. Install LLM Vision and add an AI provider in its integration
2. That's all: Camera Auto Notify finds the provider, and *Global Settings* gets an *LLM Vision* section

| Setting | Default | |
|---------|---------|-|
| *Use LLM Vision* | On | Off sends nothing to LLM Vision from any camera, whatever each camera's settings say |
| *Provider* | The first | Which of LLM Vision's providers |
| *Model* | The provider's own | Such as a larger model, where the provider's default misses detail |
| *Frames* | 3 | How many frames of a Frigate review's clips are sent, those with the most movement |
| *Image width* | 1280 pixels | Each image is scaled to this width before it's sent |

More frames and wider images show more, such as something carried, but cost more tokens on each call. In an early
test, three frames at 1280 pixels with a small model described someone dragging a log with a hookaroonie as
jogging, where Frigate's GenAI, with more of the review to look at, saw the tool. Try more frames, then a larger
model, one at a time.

Each call to LLM Vision is a call to the AI provider, which may cost money or use a free tier's quota. Where Frigate's
GenAI uses the same provider account, they share it.

## Frigate Cameras

In a camera's or zone's settings, *Vision Analysis* has *Analyzer*, the analyzer reviews are sent to, LLM Vision
as *Global Settings* sets it being the only one so far. *Analysis* chooses how: the camera's image or the review's
clip analysed before the first notification, the clip analysed after it, or not at all, as set out in
[Vision Analysis](vision_analysis.md#the-four-options). *Send* chooses which reviews:

| Choice | What's sent |
|--------|-------------|
| *Automatic* | Alerts, where Frigate's GenAI summaries aren't used for the camera, or it's analysed before notifying, and otherwise nothing |
| *Alerts* | Each alert notified |
| *Alerts and detections* | Each review notified |

A review is only sent if it was to be notified, after the camera's filters, cooldown and rules, so what isn't notified costs
nothing. LLM Vision fetches the clips of the review's objects from Frigate, and what it says updates the notification
already sent, as a Frigate GenAI summary does: its title and description, a priority by its threat level, the
camera's other *Vision Analysis* settings for the threat priorities, the lowest threat level and the image shown, and its *Late
Analysis* settings for when it comes long after the review ended, as for Frigate's GenAI. The image shown is only
what's notified: LLM Vision is sent the review's clips, of which it looks at *Frames* frames. See [When GenAI Is Late](genai.md#when-genai-is-late).

With Frigate's GenAI on too, each updates the notification as it comes.

## ONVIF Cameras

An ONVIF camera's settings have a second list of events, *Send to the analyzer*, in their own *Vision Analysis*
section, collapsed until opened, with *Analysis* and *Wait for analysis*, as for a Frigate camera. To begin with, an
event there is analysed by the camera's snapshot as it starts, and notified only if LLM Vision says something
happened, with its title and description, at the camera's priority, raised by the threat level. So a line crossed by
a shadow isn't notified, and one crossed by a person is. *Analyse a clip of the stream, then notify* sends a few
seconds of the camera's stream instead, and *Notify, then analyse the image* notifies first. If LLM Vision is slow,
fails or is switched off, the event is notified as it is. See [Other Sources](vision_analysis.md#other-sources).

Digital inputs, relays, storage failures and recordings aren't offered, since a model can't add anything to them. An
event can be in one list or the other, not both. The quiet period applies before anything is sent.

## anpr2mqtt Cameras

anpr2mqtt has already read the plate or found the face, so LLM Vision isn't asked to again: it describes what's
going on around it, such as a delivery van backing up, or someone with their face covered.

Each anpr2mqtt camera's entries, one for its plates and one for each other event such as a face, have a *Vision
Analysis* section, collapsed until opened, with *Analysed*. It lists the camera's events added to Camera Auto
Notify, and what's chosen in one entry is the same in the camera's others, as are *Analysis* and *Wait for
analysis*. To begin with, as each chosen event is notified, its images are sent to LLM Vision, the face then the
whole scene, or the plate image, and the notification is updated with what it says happened, at a higher priority if
it sees a threat, never lower. *Analyse the image, then notify* waits for that before notifying, and *Analyse a clip
of the stream, then notify* sends a few seconds of the linked camera's stream. Where it says nothing happened, the
event is notified as it is, since anpr2mqtt has already found something.

For a plate, the description goes before the plate's history, and only through Supernotify, since without it
phones are sent no tag to update the notification by.

## Compared with LLM Vision's Blueprint

LLM Vision's own *AI Event Summary* blueprint, as of v1.6.0 and the v1.8.0 beta, notifies from LLM Vision with an
automation. The two can't both describe the same camera without notifying twice.

| | LLM Vision's blueprint | Camera Auto Notify |
|---|---|---|
| Setting up | An automation from the blueprint for a set of cameras, with about 40 inputs in five sections | Found once LLM Vision has a provider. Global settings, and one choice for each camera |
| What starts it | A camera entity changing to a state, such as `recording`, or a motion sensor for each camera, in the same order as the cameras | A Frigate review notified, after the camera's labels, zones, severity, cooldown and rules, or an ONVIF event chosen |
| What's sent | A few seconds of the camera's live stream, recorded from when it starts, by `stream_analyzer` | The clips of the review's objects from Frigate, by `video_analyzer`, once the review ends. For ONVIF, the camera's snapshot |
| What comes back | Free text, with an optional title | A title, a description, whether anything happened and a threat level, by a JSON schema |
| Priority | Fixed, with optional critical alerts on iPhones | By the threat level, as for Frigate's GenAI summaries |
| Filtering out nothing happening | *Important*, experimental: a second call to the model, on a snapshot, to classify the event first | *Activity* in the same answer, for ONVIF events. Frigate reviews are filtered by Frigate before anything's sent |
| Who's notified | Home Assistant app devices, by `notify.mobile_app_*` | Through [Supernotify](https://supernotify.rhizomatics.org.uk) where installed, to any delivery, such as phones, e-mail or chimes, with its scenarios. Otherwise notify entities |
| The notification | Sent first with a snapshot or a live preview on iPhones, then updated with the summary, or sent once with it | The camera's usual notification, with Frigate's image, clip and buttons, updated with the description on the same tag |
| Repeats | A cooldown for the whole automation, 10 minutes by default | Each camera's own cooldown, and each ONVIF camera's quiet period |
| Phone settings | Android colour, icon, channel, stickiness and text to speech. iPhone sound, volume and critical alerts | By Supernotify's deliveries and scenarios |
| Frigate's GenAI too | Not known of | Set separately, and both can update the same notification |
| Provider busy | Fails | Tried once more after 45 seconds |
| Prompt | Your own, in the blueprint | Camera Auto Notify's own, in Home Assistant's language. Not yet changeable |
| Memory | Optional | Not yet |
| Other cameras | Any camera entity | Frigate, ONVIF and anpr2mqtt cameras only, so far |

## Known Limitations

- Only the first Frigate server's clips can be fetched by LLM Vision
- Nothing yet compares LLM Vision with Frigate's GenAI: that's the [Source Report](../developer/rfcs/rfc0017_source_report.md)'s
- A failed call is logged as a warning, and leaves the notification as it was. Where the provider was busy or rate
  limited, as Gemini often is on its free tier, it's tried once more after 45 seconds first. LLM Vision's own
  *Fallback provider*, in its *Settings* entry, can also send a failed call to a second provider
