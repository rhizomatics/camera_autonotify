---
icon: material/image-search-outline
description: How AI looks at what a camera saw before or after it's notified, by an analyzer Camera Auto Notify calls, such as LLM Vision, or by Frigate's own GenAI, which it chooses whether to use.
---
# Vision Analysis

Vision analysis is an AI looking at what a camera saw, and saying what happened. Each answer gives a title, a
description and a threat level, normal, suspicious or critical. It also says whether anything happened that's
worth telling anyone about. The notification then says what the AI said, at a priority set by the threat level.

## Two Kinds of Analysis

Camera Auto Notify gets an analysis in one of two ways, and what comes back is used in the same way.

| | Triggered by Camera Auto Notify | Run by something else |
|---|---|---|
| Example | An analyzer, such as [LLM Vision](llm_vision.md) | [Frigate's GenAI](genai.md) |
| Who decides when it runs | Camera Auto Notify, by the camera's *Analysis* and *Send* settings | Frigate, by its own config, whether or not Camera Auto Notify uses it |
| Who pays for it | A call to the analyzer's AI provider for each review sent, and none for those not sent | Frigate's provider, for every review Frigate is set to summarise |
| What Camera Auto Notify chooses | Which reviews are sent, whether it's the image or the clip, and whether the first notification waits for it | Whether its summaries are used, *Use Frigate GenAI reviews*, and how long an ended review is kept for them, *Wait for GenAI* |
| When it can come | When it's asked for: as the review starts, for an image, or as Frigate ends the review, for a clip | Only once Frigate has ended the review, and then in Frigate's own time |

Whichever kind it is, the answer is a summary like any other. The camera's *Vision Analysis* settings give its
priority by threat level and leave out anything below *Lowest threat level*. *Image shown* picks the picture
notified with it. The *Late Analysis* settings say how long ago it happened, and change its priority, when it comes
long after the review ended. A camera can use both at once: each updates the same notification as it comes.

Switching Frigate's summaries off in Camera Auto Notify only stops them being used here. Frigate still makes them,
and its provider still charges for them, until review GenAI is switched off in Frigate's config.

## The Four Options

A Frigate camera's or zone's *Vision Analysis* section has *Analysis*, for how its reviews go through the analyzer:

| Option | First notification | Then |
|---|---|---|
| *Not analysed* | As soon as the review is seen, with what Frigate says | Nothing from the analyzer. Frigate's GenAI summaries still update it, if used |
| *Analyse the image, then notify* | Held while the camera's image, as the review starts, is analysed, then sent as the analyzer says. Not sent at all if it says nothing happened | Updates for the rest of the review, as usual |
| *Analyse the clip, then notify* | Held until Frigate ends the review and the clip is analysed, then sent as the analyzer says. Not sent at all if it says nothing happened | Nothing more, the review being over |
| *Notify, then analyse the clip* | As soon as the review is seen, with what Frigate says | Updated with the clip's analysis, once Frigate has ended the review |

*Notify, then analyse the clip* is the default, and was the only option before.

With either *then notify* option, the first notification waits at most *Wait for analysis*, 15 seconds to begin
with. If the analyzer hasn't answered by then, or fails, or answers below *Lowest threat level*, the review is
notified as it is, as with *Notify, then analyse the clip*. An answer that comes later is an update, marked late if
it's late. So a slow or failing analyzer only delays a notification, and never loses one.

*Send* chooses which reviews are analysed: alerts, or alerts and detections. *Automatic* sends alerts where Frigate's
own summaries aren't used for the camera, or where an analysis before the first notification is chosen, and nothing
otherwise.

### Choosing

- **The image** is quick. A call on a snapshot answered in about 2 seconds on a test install. But it sees a single
  moment, so it misses what someone is doing, and can't tell walking from running.
- **The clip** sees what happened, but it's only ready once Frigate ends the review. That's at least the review's
  cutoff after the object was last seen, about 40 seconds for alerts by default. So *Analyse the clip, then notify*
  needs a *Wait for analysis* of more than a minute, or it always falls back to notifying as it is.
- **Notify, then analyse the clip** tells you at once, and tells you more when it can. It suits a camera where
  knowing straight away matters more than the first notification being right.
- **Not analysed** costs nothing, for a camera where Frigate's GenAI is enough, or where nothing needs describing.

How long each analyzer takes, and how often it falls back, is for the
[Source Report](../developer/rfcs/rfc0017_source_report.md), which tracks each source's and analyzer's performance.

## Other Sources

ONVIF and anpr2mqtt cameras choose which of their events are sent to the analyzer, and have the same four options
for them, with the same *Wait for analysis* and the same fallback. Two things differ, since they have no recordings
of their own:

- **The clip** is *Clip length* seconds of the camera's stream, 5 to begin with, recorded as the event starts, by
  LLM Vision's `stream_analyzer`. Longer sees more, but holds the notification longer and costs more tokens, so
  *Wait for analysis* needs to be longer than *Clip length*. For anpr2mqtt it's the linked camera's stream, and with no linked camera, the event is
  notified as it is.
- **Notifying first**, it's the image that's analysed after: the camera's snapshot for ONVIF, and anpr2mqtt's own
  images, the face then the whole scene, or the plate image.

| | ONVIF | anpr2mqtt |
|---|---|---|
| To begin with | *Analyse the image, then notify*, since a camera's own detection is often noisy | *Notify, then analyse the image*, since anpr2mqtt has already read a plate or found a face |
| Where the analyzer says nothing happened | Not notified, so a line crossed by a shadow isn't | Notified as it is, since anpr2mqtt has already found something |
| Shared | Each camera's own | The same in each of the camera's entries, as its choice of events is |

An event that can't be analysed, such as with LLM Vision switched off in *Global Settings*, is notified as it is.
