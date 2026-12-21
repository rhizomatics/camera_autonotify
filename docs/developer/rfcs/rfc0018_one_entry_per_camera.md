# RFC 0018 - One Entry per Camera

| Raised | Status | Closed | Implementation |
|---|---|---|---|
| 2026-12-21 | Idea |  |  |

2026-12-21, needs experiments before it can be decided

## Summary

Make each physical camera one Camera Auto Notify entry, with a config subentry for each source that sees through
it: Frigate, ONVIF, anpr2mqtt, Image Processing. Settings that are about the camera, such as who's told and its
LLM Vision use ([RFC 0016](rfc0016_llm_vision.md)), are set once. Settings that are about a source, such as Frigate's
zones or ONVIF's events, stay with that source. Which sources are the same camera is then something the user can
see and change, rather than found by name at notification time.

## Motivation

On the live install the driveway camera has three entries, *Driveway* from Frigate, *Driveway Camera* from
anpr2mqtt and *driveway cam (ONVIF)*. Each has its own:

- targets, deliveries and scenarios, set three times to be told the same way
- device, each linked to its source's device, so the camera shows three times on Camera Auto Notify's page
- health check, with ONVIF's going offline left to Frigate's only by matching names
  ([ONVIF Cameras](../../usage/onvif.md#cameras-in-frigate-too))
- linked camera, found by name or area, which the user only sees by its result

[RFC 0016](rfc0016_llm_vision.md) makes this worse. An ONVIF line crossing sent to LLM Vision could use Frigate's
clip, and should be held back if Frigate already notified the same thing, but nothing joins the two entries but a
name. The [Source Report](rfc0017_source_report.md) needs the same pairing to say what one source saw and another
didn't.

## What subentries offer

Config subentries are in every Home Assistant release this supports, and are already used here for rules and plate
categories, on the *Global Settings* entry.

| Can | Can't |
|-----|-------|
| Be added by the user, by a subentry flow's `user` step, or by the integration, `async_add_subentry` | Have an options flow. Only `reconfigure`, which edits the subentry's data |
| Own devices, `config_subentry_id` in the device registry, and entities, `async_add_entities(config_subentry_id=...)` | Be disabled on their own. Only the whole entry can be |
| Be listed under their entry on the integration's page, each with its own menu | Be discovered. Discovery makes an entry, not a subentry |
| Have a `unique_id` within their entry | Be moved from one entry to another. Only removed from one and added to the other |

## Design ideas

These are to try out, not yet decided:

- **The entry** is the camera: its name, area, targets, deliveries, scenarios, priority defaults, health check and
  LLM Vision use, in its options flow, as a Frigate camera's are now
- **A subentry** for each source of it, with that source's own settings in its data, edited by `reconfigure`: a
  Frigate camera's labels and zones, an ONVIF camera's events, anpr2mqtt's linked camera and plate settings
- **The device** is the entry's, linked to each source's own device by their identifiers, so the camera is shown
  once. Or a device for each subentry, as now, which loses that but keeps each source's own page
- **Discovery** of a source that matches an existing camera, by the linked-camera rules used now, offers to add it
  to that camera, as a discovered flow whose step adds a subentry, and offers a new camera otherwise
- **Moving** a source to another camera is a choice in its subentry's menu, done as remove and add
- **Zones** of a Frigate camera stay entries of their own for now, since each has its own targets

## Experiments

Needed, paired on a development instance, before this can be decided:

1. **Settings in a subentry's `reconfigure`**: whether its form can have the sections, selectors and suggested
   values of the camera settings now, and how it looks next to the entry's own options
2. **Discovery into a subentry**: whether a discovered flow can end by adding a subentry to another entry, and how
   the *Discovered* card reads for it
3. **Devices**: one device for the camera, linked to three sources' devices, against a device per subentry. Which
   shows better on the camera's device page, Frigate's, ONVIF's and the integration's
4. **No disable**: whether removing a subentry, and offering it again as discovered, is enough for not wanting one
   source of a camera for a while, or whether a switch in its data is needed
5. **Migration** of the live install's 14 entries to cameras with subentries. Each entry's options split between the
   camera and the source, where two entries for the same camera disagree on targets, and what's kept of
   notification tags and the tracker's state
6. **Diagnostics and repairs**: how issues raised for one source of a camera, such as *source gone*, read when it's
   a subentry

## Questions

- Whether a camera only in one source, most installs' only kind, gets anything from this but another level to
  click through. Perhaps an entry with one subentry can be shown and edited as one
- Whether anpr2mqtt's other events ([RFC 0015](rfc0015_anpr2mqtt_events.md)), which are entries of their own now,
  become subentries of the camera's anpr2mqtt subentry, or of the camera's
- Whether this waits for a major version, since it changes every entry
