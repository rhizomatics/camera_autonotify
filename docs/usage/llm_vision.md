---
icon: material/eye-outline
description: LLM Vision describing what cameras see with its AI provider, for Frigate reviews and ONVIF events, switched on or off in one place, with no blueprint.
---
# LLM Vision

!!! warning "Experimental"

    A first working version of [RFC 0016](../developer/rfcs/rfc0016_llm_vision.md), to try out. Its settings may
    change.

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
| *Model* | The provider's own | |

Each call to LLM Vision is a call to the AI provider, which may cost money or use a free tier's quota. Where Frigate's
GenAI uses the same provider account, they share it.

## Frigate Cameras

In a camera's or zone's settings, *LLM Vision* has *Send to LLM Vision*:

| Choice | What's sent |
|--------|-------------|
| *Automatic* | Alerts, where Frigate's GenAI makes no summaries for the camera, and otherwise nothing |
| *Alerts* | Each alert notified, once it ends |
| *Alerts and detections* | Each review notified, once it ends |
| *Nothing* | Nothing |

A review is only sent if it was notified, after the camera's filters, cooldown and rules, so what isn't notified costs
nothing. LLM Vision fetches the clips of the review's objects from Frigate, and what it says updates the notification
already sent, as a Frigate GenAI summary does: its title and description, a priority by its threat level, and the
camera's *GenAI* settings for the image, the lowest threat level and late descriptions.

With Frigate's GenAI on too, each updates the notification as it comes.

## ONVIF Cameras

An ONVIF camera's settings have a second list of events, *Send to LLM Vision*. An event there isn't notified by
itself. As it starts, the camera's snapshot is sent to LLM Vision, and it's notified only if LLM Vision says something
happened, with its title and description, at the camera's priority, raised by the threat level. So a line crossed by
a shadow isn't notified, and one crossed by a person is.

Digital inputs, relays, storage failures and recordings aren't offered, since a model can't add anything to them. An
event can be in one list or the other, not both. The quiet period applies before anything is sent.

## Known Limitations

- Only the first Frigate server's clips can be fetched by LLM Vision
- Nothing yet compares LLM Vision with Frigate's GenAI: that's the [Source Report](../developer/rfcs/rfc0017_source_report.md)'s
- A failed call is logged as a warning, and leaves the notification as it was. Where the provider was busy or rate
  limited, as Gemini often is on its free tier, it's tried once more after 45 seconds first. LLM Vision's own
  *Fallback provider*, in its *Settings* entry, can also send a failed call to a second provider
