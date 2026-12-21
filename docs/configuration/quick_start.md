---
title: Quick Start
icon: material/rocket-launch
description: Quickly install and get operational
---

# Quick Start

## What You Need

- Home Assistant 2026.7 or later
- One or more of:
  - [Frigate integration](https://docs.frigate.video/integrations/home-assistant/), with MQTT set up in Home Assistant, using the same broker as Frigate
  - OpenALPR or another Image Processing integration
  - A camera in Home Assistant's [ONVIF integration](https://www.home-assistant.io/integrations/onvif/), reporting its own events
  - ANPR2MQTT running somewhere in your network listening for camera uploads and publishing to MQTT
- Home Assistant's external URL, or its internal one, set in *Settings*, *System*, *Network*, for the snapshot and clip links
- [Supernotify](https://supernotify.rhizomatics.org.uk), installed from Marketplace, for anything beyond a plain notification
  - Optional, however without Supernotify there is only a plain text notification, with no snapshot or links, sent to every phone with the Home Assistant app unless you choose other notify entities


## Install

[![Open in Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=rhizomatics&repository=camera_autonotify&category=integration)

1. Use the button above, or look for **Camera Autonotify** in the Home Assistant Marketplace (its one of the default repositories), install it and restart Home Assistant
2. In *Settings*, *Devices & services*, choose *Add integration* and pick *Camera Auto Notify*
3. Submit, and each supported camera is offered as *Discovered* on the *Devices & services* page, as any device found is, and so is any you add later. Choose *Add* on each you want, or *Ignore*
4. For an ONVIF camera, choose which of its events to notify as you add it, none being chosen to begin with. See [ONVIF Cameras](../usage/onvif.md)

Each camera added is listed on the integration's page, alongside *Global Settings*, and notifies with no further settings.

To add a camera that wasn't offered, or one you ignored, choose *Add camera* on Camera Auto Notify's page. It lists everything found and not yet added, from Frigate, anpr2mqtt, image processing and ONVIF, each titled with where it's from.

To stop the notifications for a camera, disable it rather than delete it, since a deleted camera is offered again.

### Setting Up Without Asking

Each source has its own *Advanced* section in *Global Settings*, *Advanced - Frigate*, *Advanced - anpr2mqtt* and *Advanced - Image Processing*, with two choices: *Find automatically*, on, which offers what's found as *Discovered*, and *Set up without asking*, off. *Advanced - ONVIF* has only the first, since an ONVIF camera's events have to be chosen.

Turn that on and everything of that source found is set up straight away, without being offered first. Turn *Find automatically* off and nothing of it is found at all.
