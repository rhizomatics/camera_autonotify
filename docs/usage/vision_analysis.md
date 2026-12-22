---
icon: material/image-search-outline
description: How AI looks at what a camera saw before or after it's notified, by an analyzer Camera Auto Notify calls, such as LLM Vision, or by Frigate's own GenAI, which it chooses whether to use.
---
# Vision Analysis

Vision analysis is an AI looking at what a camera saw, and saying what happened. Each answer gives a title, a
description and a threat level, normal, suspicious or critical. It also says whether anything happened that's
worth telling anyone about. The notification then says what the AI said, at a priority set by the threat level.

## Analyzers

An analyzer is something Camera Auto Notify sends what a camera saw to. Each is an entry of its own, listed with the
cameras on Camera Auto Notify's page, and is one of two kinds:

| Kind | Sent | Called |
|---|---|---|
| Image analyzer | A snapshot: a Frigate camera's as the review starts, an ONVIF camera's as its event starts, or anpr2mqtt's images of the plate or face and the scene | LLM Vision's `image_analyzer` |
| Video analyzer | A clip: a Frigate review's own, once Frigate ends the review, or for ONVIF and anpr2mqtt, *Clip length* seconds of the camera's stream | LLM Vision's `video_analyzer` for Frigate, `stream_analyzer` for a stream |

Once [LLM Vision](llm_vision.md) is installed, Camera Auto Notify adds two analyzers by itself, *LLM Vision Image
Analysis* and *LLM Vision Video Analysis*. Each has its own settings: the AI provider, the model, *Image width*, and
for the video analyzer, *Frames* and *Clip length*. So the two can use different providers or models.

A camera's *Analyzer* setting chooses one, and so chooses whether its image or its clip is analysed. Left empty, a
Frigate camera uses the video analyzer, and an ONVIF or anpr2mqtt camera the image analyzer.

To stop using an analyzer, disable its entry rather than delete it: a deleted one is added again. To stop them being
added, turn off *Find automatically* in *Advanced - LLM Vision* in *Global Settings*.

## Two Kinds of Analysis

Camera Auto Notify gets an analysis in one of two ways, and what comes back is used in the same way.

| | Triggered by Camera Auto Notify | Run by something else |
|---|---|---|
| Example | An analyzer, such as [LLM Vision](llm_vision.md) | [Frigate's GenAI](genai.md) |
| Who decides when it runs | Camera Auto Notify, by the camera's *Analysis* and *Send* settings | Frigate, by its own config, whether or not Camera Auto Notify uses it |
| Who pays for it | A call to the analyzer's AI provider for each review sent, and none for those not sent | Frigate's provider, for every review Frigate is set to summarise |
| What Camera Auto Notify chooses | Which reviews are sent, to which analyzer, so whether it's the image or the clip, and whether the first notification waits for it | Whether its summaries are used, *Use Frigate GenAI reviews*, and how long an ended review is kept for them, *Wait for GenAI* |
| When it can come | When it's asked for: as the review starts, for an image, or as Frigate ends the review, for a clip | Only once Frigate has ended the review, and then in Frigate's own time |

Whichever kind it is, the answer is a summary like any other. The camera's *Vision Analysis* settings give its
priority by threat level and leave out anything below *Lowest threat level*. *Image shown* picks the picture
notified with it. The *Late Analysis Handling* settings say how long ago it happened, and change its priority, when it comes
long after the review ended. A camera can use both at once: each updates the same notification as it comes.

Switching Frigate's summaries off in Camera Auto Notify only stops them being used here. Frigate still makes them,
and its provider still charges for them, until review GenAI is switched off in Frigate's config.

## The Options

A camera's *Vision Analysis* section has *Analysis*, for how its reviews or events go through the analyzer:

| Option | First notification | Then |
|---|---|---|
| *No analysis* | As soon as the review is seen, with what Frigate says | Nothing from the analyzer. Frigate's GenAI summaries still update it, if used |
| *Wait for analysis* | Held while the analyzer looks, then sent as it says. Not sent at all if it says nothing happened | Updates for the rest of the review, as usual |
| *Notify first, then send the analysis* | As soon as the review is seen, with what Frigate says | Updated with what the analyzer says |

With the analyzer's kind, that makes four ways for a Frigate review:

| | Image analyzer | Video analyzer |
|---|---|---|
| *Wait for analysis* | The camera's image as the review starts is analysed, then the review is notified | Held until Frigate ends the review and its clip is analysed, then notified, with nothing more to follow, the review being over |
| *Notify first, then send the analysis* | Notified at once, then the camera's image is analysed, and the notification updated | Notified at once, then updated with the clip's analysis once Frigate ends the review |

*Notify first, then send the analysis*, by the video analyzer, is the default, and was the only way before.

With *Wait for analysis*, the first notification waits at most *Wait for analysis* seconds, 15 to begin with. If the
analyzer hasn't answered by then, or fails, or answers below *Lowest threat level*, the review is notified as it is,
as with *Notify first, then send the analysis*. An answer that comes later is an update, marked late if it's late.
So a slow or failing analyzer only delays a notification, and never loses one.

*Send* chooses which reviews are analysed: alerts, or alerts and detections. *Automatic* sends alerts where Frigate's
own summaries aren't used for the camera, or where *Wait for analysis* is chosen, and nothing otherwise.

### Choosing

- **The image analyzer** is quick. A call on a snapshot answered in about 2 seconds on a test install. But it sees
  a single moment, so it misses what someone is doing, and can't tell walking from running.
- **The video analyzer** sees what happened, but a Frigate review's clip is only ready once Frigate ends the review.
  That's at least the review's cutoff after the object was last seen, about 40 seconds for alerts by default. So
  waiting for it needs a *Wait for analysis* of more than a minute, or it always falls back to notifying as it is.
- **Notify first, then send the analysis** tells you at once, and tells you more when it can. It suits a camera
  where knowing straight away matters more than the first notification being right.
- **No analysis** costs nothing, for a camera where Frigate's GenAI is enough, or where nothing needs describing.

How long each analyzer takes, and how often it falls back, is for the
[Source Report](../developer/rfcs/rfc0017_source_report.md), which tracks each source's and analyzer's performance.

## Checking What an Analyzer Did

Each camera sent to an analyzer has a *Last analysis* sensor, the time its last analysis finished, with these
attributes:

| Attribute | |
|---|---|
| `result` | `described`, `nothing_happened` where the analyzer saw nothing worth telling anyone about, or `failed`, with the reason in Home Assistant's log |
| `analyzer` | The analyzer's entry, such as *LLM Vision Video Analysis* |
| `title` | The title it gave, none if it failed |
| `threat_level` | `normal`, `suspicious` or `critical`, none if it failed |
| `seconds` | How long it took, with any wait to try again |

It changes for every analysis, even one that notifies nothing or comes too late to be used. Its history shows the
analyzer's action, such as LLM Vision's `video_analyzer`, as the cause. That call, the notification and any update
are tied together by Home Assistant's context. A sensor that stays *Unknown* means nothing has been sent yet.
Frigate's own GenAI isn't an analyzer, so doesn't change it.

## Other Sources

ONVIF and anpr2mqtt cameras choose which of their events are sent to the analyzer, and have the same *Analyzer*,
*Analysis* and *Wait for analysis*, with the same fallback. They have no recordings of their own, so a video
analyzer is sent *Clip length* seconds of the camera's stream, 5 to begin with, recorded as the event starts, by LLM
Vision's `stream_analyzer`. Longer sees more, but holds the notification longer and costs more tokens, so *Wait for
analysis* needs to be longer than *Clip length*, which is in the video analyzer's settings. For anpr2mqtt it's the
linked camera's stream, and with no linked camera, the event is notified as it is.

| | ONVIF | anpr2mqtt |
|---|---|---|
| To begin with | *Wait for analysis*, by the image analyzer, since a camera's own detection is often noisy | *Notify first, then send the analysis*, by the image analyzer, since anpr2mqtt has already read a plate or found a face |
| The image | The camera's snapshot | anpr2mqtt's own images, the face then the whole scene, or the plate image |
| Where the analyzer says nothing happened | Not notified, so a line crossed by a shadow isn't | Notified as it is, since anpr2mqtt has already found something |
| Shared | Each camera's own | The same in each of the camera's entries, as its choice of events is |

An event that can't be analysed, such as with its analyzer disabled, is notified as it is.
