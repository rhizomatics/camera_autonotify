# RFC 0017 - Source Report

| Raised | Status | Closed | Implementation |
|---|---|---|---|
| 2026-12-21 | Ready for Review |  |  |

## Summary

A report, over the last 7 days by default, of how each source and provider performed: how much each saw, how
late each was, how healthy it was, and what one source saw that another on the same camera didn't, with examples
to look at. It covers Frigate, Frigate's GenAI, LLM Vision ([RFC 0016](rfc0016_llm_vision.md)), ONVIF cameras and
anpr2mqtt.

It's facts, counted in code, with no AI, and needs nothing chosen to be notified. Most of it is read from what's
already kept, by Frigate and by Home Assistant's recorder, so it works from the day it's installed and covers the
week before.

It isn't [RFC 0006](rfc0006_config_health_report.md)'s config doctor, which reviews Frigate's config and logs with
AI and suggests fixes. They can be sent the same way, but are separate reports with separate settings.

## Motivation

Three questions this install has now, and that others will have:

- **Is LLM Vision any good, next to Frigate's GenAI?** That needs how soon each describes a review, how often each
  fails, and what each says, over a week, not from remembering a few notifications. Running both on every review to
  find out, as a *Compare* mode would, costs tokens on every review. The report reads what each did anyway.
- **Are my ONVIF cameras' own events worth anything?** A camera's own detection is often noisy, so none of its events
  is chosen to begin with ([ONVIF Cameras](../../usage/onvif.md)). Choosing one blind means being notified of
  everything it reports to find out. Home Assistant already records each event's entity, chosen or not. So the
  report can count a week of every event, by hour, and say how many Frigate saw too. The camera can be tried out
  without a single notification.
- **What does each source miss?** The driveway camera is in Frigate, anpr2mqtt and ONVIF. Each sees some things the
  others don't, and only examples show whether that's a fault or what each is for.

It also brings together delays measured once, by hand, from the MQTT archive in OpenObserve: the time from an object
being tracked to its review ([RFC 0012](rfc0012_events_first.md)), and how late GenAI summaries come
([RFC 0013](rfc0013_genai_lateness.md)). Users don't have that archive, and the numbers change as Frigate, its
config and the GenAI provider change.

## What's in it

### For each source

| Source | Counted | Delays | Health |
|--------|---------|--------|--------|
| Frigate | Reviews by camera and severity, objects tracked by label, objects never reviewed | Object tracked to its review: median, p90, the longest with an example. Objects notified from their event before a review ([RFC 0012](rfc0012_events_first.md)) | Time without video by camera, server unreachable, from the health checks |
| Frigate GenAI | Summaries and descriptions, reviews with GenAI on that got no summary, threat levels | Summary after its review ended, description after its object ended: median, p90 | Summaries lost, by day, so a provider's quota or outage shows |
| LLM Vision, and each analyzer | Calls by *Analysis* option, image or clip, failures by error, threat levels, answers saying nothing happened | Response after the call, and after the review started, for an image, or ended, for a clip. For an analysis before notifying, how long the first notification was held, and how often *Wait for analysis* ran out and it was notified as it was | Failures by day, the provider and model used |
| ONVIF | Each event entity's count, chosen or not, by day and hour of day | | Time unavailable |
| anpr2mqtt | Plates read, by camera, known and unknown | | Stale, from its own health check |
| Notifications | Sent by source and priority, silenced by rules, held back by cooldown or quiet period | | Supernotify failures |

LLM Vision's figures only cover calls Camera Auto Notify made, since it can only time those. They're what shows
whether analysing before notifying is fast enough on a camera, so the report says, for each camera on *Notify
first, then send the analysis*, how long an image analyzer would have held the first notification, from the image
analyzer's calls on other cameras, and for one on *Wait for analysis* by the video analyzer, how often it fell back. Its timeline's events
from anything else, such as LLM Vision's own blueprint, are counted, not timed.

### Seen by one source and not another

Each pair of sources on the same camera, matched within a window, by what both can see:

| Pair | Compared on | Window |
|------|-------------|--------|
| ONVIF and Frigate | An ONVIF motion, person or vehicle event against a Frigate object of a matching label, or any object for motion | 30 seconds |
| anpr2mqtt and Frigate | Plates only: an anpr2mqtt sighting against a Frigate object with a `recognized_license_plate`, Frigate's own LPR. Not against every car Frigate saw, since anpr2mqtt only tracks plates | 60 seconds |
| Frigate GenAI and LLM Vision | The same review, where both described it: threat level agreed or not | |

The same camera is the linked camera each source already finds, as ONVIF and anpr2mqtt do now. For each pair:

- how many were seen by both, by only one, and by only the other
- where both read a plate, how often they read it differently
- up to five examples of each "only", most recent first, each with its time, what was seen, and a link to look at
  it: the Frigate review or event where there is one, and otherwise Frigate's recording of that camera at that time.
  Frigate records continuously on most installs, so an ONVIF event that Frigate made no review of can still be
  watched

An event that only one source can see, such as a doorbell button or tamper, isn't compared, only counted.

### What it might say, for the driveway

An illustration of the layout. The figures are made up, not measured.

> **Driveway, 14 to 21 December**
> Frigate: 212 reviews (31 alerts), 480 objects, 9 never reviewed. Tracked to reviewed: median 1s, p90 4s, longest
> 412s, a van in pend on the 19th.
> Frigate GenAI: 29 of 31 alerts summarised, median 51s after the review ended. 2 lost on the 20th, Gemini 503.
> ONVIF *Cell motion detection*: 1,412 events, 61 also seen by Frigate. Busiest 07:00 to 09:00. *Line crossed*: 18,
> 16 also seen by Frigate.
> anpr2mqtt: 44 plates, 40 also read by Frigate LPR, 3 read differently. 4 only by anpr2mqtt, 2 only by Frigate.

## Where the facts come from

Most of it is read when the report runs, from what's already kept:

| From | Gives | Back as far as |
|------|-------|----------------|
| Frigate's API, `/api/reviews` and `/api/events`, through the Frigate integration's client | Reviews, objects, their times, labels, zones, plates, and whether each has a summary or description | Frigate's retention, usually longer than 7 days |
| Home Assistant's recorder | Every ONVIF event entity's changes, anpr2mqtt's plate sensors, camera and health entities' availability | The recorder's `purge_keep_days`, 10 by default |
| LLM Vision's `llmvision.get_events` | Its timeline's events | Its own retention |

Some things can only be measured as they happen, so Camera Auto Notify keeps them from the day this is installed:

- when each GenAI summary and description came: Frigate keeps a summary, not when it was written. The tracker
  already measures this for [RFC 0013](rfc0013_genai_lateness.md), and would keep it
- when an object first qualified for notification, in a wanted zone and not stationary, which Frigate doesn't keep.
  From Frigate's API alone, the delay is the object's start to its review's start, which the report labels as such
  until there's a week of its own
- each LLM Vision call's time, result and error, the *Analysis* option it was for, and whether the first
  notification waited for it, and for how long
- notifications sent, silenced or held back, and why

These are kept in Home Assistant's storage, one small record each, for as long as the longest period a report can
cover, 30 days, and nothing of an image.

An ONVIF event entity the user has left out of the recorder can't be counted, and the report says so for that
entity.

## Running it

| Where | What |
|-------|------|
| An action, `camera_autonotify.source_report` | Returns the report as a response, for any period up to 30 days, for all cameras or some. For a dashboard, a script or Assist |
| A button in *Global Settings* | Sends it now, as below |
| *Source Report* section in *Global Settings* | Send it every week, or day, at a time, off to begin with. Deliveries default to Supernotify's e-mail, as the periodic GenAI report's |

It's laid out by Camera Auto Notify, not a model, so the same thing is always in the same place: a short summary
first, then a section for each camera, then each pair compared, then examples. E-mail uses the rich layout of
[RFC 0007](rfc0007_rich_email.md). Without Supernotify, the button and schedule write it as a persistent
notification in Markdown, and the action works as it is.

## Trying out an ONVIF camera

[ONVIF Cameras](../../usage/onvif.md) gets a section on choosing events from the report rather than guessing:
leave the camera added with nothing chosen, run the report, and choose the events that were few, matched what Frigate
saw, or saw what Frigate couldn't. Each ONVIF camera's settings show the last 7 days' count beside each event's
name, from the same figures, so the choice is made with them in front of it.

## Questions

1. **ONVIF to Frigate labels**: which ONVIF kinds match which Frigate labels, beyond person, vehicle and motion.
   Pets, by `dog` and `cat`, seem safe, faces and visitors less so.
2. **Frigate recordings for examples**: Frigate's recording link needs its notification proxy, or Frigate's own UI,
   to be reachable from where the report is read. E-mail read away from home may not be able to open either.
3. **Several Frigate servers**: one section each, or the camera's, as now.
4. **Size**: an install with many cameras makes a long e-mail. Perhaps a summary only, unless asked for one camera.

## Spikes, against the live install

1. Count a week of each ONVIF event entity from the recorder, and see how many of them the recorder has at all
2. Match a week of anpr2mqtt sightings against Frigate's objects with `recognized_license_plate`, to set the window
3. The object-to-review delay from Frigate's API alone, against [RFC 0012](rfc0012_events_first.md)'s figures from
   MQTT, to see how close it is
