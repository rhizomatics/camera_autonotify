---
icon: material/road-variant
description: Future plans and ideas for Camera Autonotify
---

# Roadmap

## Major Changes

See [RFCs](../developer/rfcs/index.md)

## Wish list

- Support more NVRs: Viseron and Shinobi as candidates, and UniFi Protect, proposed in
  [RFC 0010](../developer/rfcs/rfc0010_unifi_protect.md)
- More vision analysis services, beside LLM Vision ([RFC 0016](../developer/rfcs/rfc0016_llm_vision.md)), each
  offered in a camera's *Vision Analysis* section once it's set up:
    - Home Assistant's own AI Task, `ai_task.generate_data` with a `structure` and the camera's image as an
      attachment, which any AI Task provider answers, with nothing else to install. The likeliest second, since
      it's in Home Assistant itself and needs no integration of its own to keep up with
    - [Event Reel](https://github.com/oddhus/event-reel), which describes cameras through AI Task, and offers a way
      off LLM Vision. Its `event_reel.describe` takes a camera, a video or frames, and labels, and answers with a
      title and description, but no threat level or whether anything happened, so its answer would only ever update
      the text. Its `event_reel_event` might instead make it a source. Ideas worth taking from it: a shorter cooldown
      when the AI saw nothing or failed, a backup camera for the same place when the first's frames fail, extra
      instructions for each camera, and one job at a time for a local model
- More analyzers: an *Add analyzer* button, making another analyzer entry. An analyzer is a named way of
  analysing, not a service: the vision analysis service it uses, with that service's settings, such as LLM Vision's
  provider and model, and its own prompt, max tokens, frames and image width. Started in 1.4.0: LLM Vision's image
  and video analyzers are entries of their own, added by themselves, with the provider, model, frames, image width
  and clip length, and a camera's *Vision Analysis* chooses one by its entry. Still to come, so one service can have
  several of each kind:
    - LLM Vision with a prompt for the drive, about vehicles and deliveries, and another for the garden, about
      wildlife, each chosen by the cameras it suits
    - A small, cheap model by day, and a larger one at night, with a prompt for infrared's grey images. Chosen by
      the sun, a schedule or the camera's night mode, either as a day and a night analyzer in the camera's
      settings, or by a rule ([RFC 0005](../developer/rfcs/rfc0005_rules.md)) choosing the analyzer
    - The prompt changes, but not what's asked for: the JSON schema of title, description, threat level and whether
      anything happened stays Camera Auto Notify's, so every analyzer's answer is read the same way. A prompt of
      your own replaces only the instructions, with the camera's name and what it saw still filled in
    - Max tokens and the prompt as settings of each analyzer
    - An analyzer for a service not known here, by its action and what it takes. Hard, since Home Assistant has no
      way to use an action's schema as a template: a field taking a camera only takes a real one, not a placeholder
      for the camera being notified, and each answer still has to be read as a title, description and threat level.
      Likely a choice of action, then which of its fields takes the camera or image, which takes the prompt, and
      which part of its response is which
- Distinguish live view from snapshot - one off vs ongoing
- Centralise the notification settings, with per camera override
- Use frigate event id as tag
- Plain email format for info
- Richer periodic GenAI report, in steps:
    - *Plain or HTML* choice for e-mail. Frigate's report is Markdown, by its prompt's fixed layout (`# Security Summary`, `## Overview`, `## Timeline` of `**HH:MM** | Camera | ✓/⚠️/🔴` entries, `## Summary`), so HTML is that converted, sent as Supernotify's `message_html`, and plain is it with the Markdown stripped, rather than the raw `#` and `**` sent today. Don't parse the layout itself, since Frigate's prompt can change in any release
    - The reviews of concern beside the report, the same ones Frigate chose (overlapping the hours, ended, with GenAI metadata, threat level or other concerns, see `summary.found`), each with camera, time, threat level, and its `review_thumbnail.webp` and `review_preview.gif` through the notification proxy, which needs no login. Frigate returns no review ids with its report, so matching an entry of the timeline to its review would be by camera and time, Frigate title-casing camera names and using its container's time zone
    - A Supernotify template for the report, given the HTML and the reviews as data, rather than HTML built here
    - Supernotify changes: every transport that can show rich HTML, not just e-mail, honouring `message_html`, and its HTML templates extended beyond e-mail
    - Not Frigate's `preview.mp4` for the report's hours (Frigate integration v5.15.7 preview proxy): it needs a Home Assistant login, is per camera, and Frigate only uses the first hourly preview file of the range
- Say in the docs that Frigate behind an authenticating reverse proxy (Basic or Bearer, Frigate integration v5.15.7 on) works, once tested, since the health check uses the Frigate integration's own client
- From the review of Frigate 0.19, at its first beta:
    - A *Describe* button on a notification, asking Frigate's GenAI to describe the tracked object on demand, for a camera where describing everything would be too slow or costly. By `/api/events/{id}/description/regenerate` with `force`, which works where the camera's own object descriptions are off, so long as Frigate has a GenAI provider set up. The description then updates the notification, as the others do. Only a Frigate admin can ask for one, so not where the Frigate integration logs in as a viewer
    - Frigate's own notices, from `/api/notices`, such as hardware it couldn't find, notified along with camera health or listed in the config health report ([RFC 0006](../developer/rfcs/rfc0006_config_health_report.md)). New in 0.19, so wait until it's released and the API has settled. These need an admin too
- Minor items left over from [RFC 0004](../developer/rfcs/rfc0004_richer_frigate.md) - smaller than its scope, and not moved to another RFC:
    - GenAI review summaries carry `observations`, a list of short sentences, and a `confidence`, neither used. `observations` could make a better message than `shortSummary` for a long review, and `confidence` could quieten a summary GenAI wasn't sure of
    - A floor on Frigate's detection confidence, the tracked object's `top_score`, below which a review isn't notified, or is quieter
    - Pass RFC 0004's facts on to Supernotify as data, in Camera Auto Notify's own schema, once Supernotify has a field that isn't passed on to transports (as `source`, Supernotify #293)
    - An update of its own when a plate is read, or a face isn't recognised, rather than only in the notifications sent anyway
    - PTZ: the integration's `frigate.ptz` as an action, moving a camera to a preset, and `async_get_ptz_info` for the preset names. Left out of RFC 0004 until someone asks
- Supernotify v2.19.0's fallback URLs and help link are used from 0.11.0. Left:
    - once Supernotify's "Image Notes" is scheduled (on its roadmap, not in v2.19.0, to be designed first, likely as template variables for the image's source and a note, so it works with templates, plain e-mail and every transport), pass what it then needs, possibly the event's time, and drop the caveat from How It Works. Don't send `event_time` before then
