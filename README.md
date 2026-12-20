# Camera Auto Notify

[![Rhizomatics Open Source](https://img.shields.io/badge/rhizomatics%20open%20source-lightseagreen)](https://github.com/rhizomatics) [![managed by hq](https://raw.githubusercontent.com/rhizomatics/hq/main/assets/badge-managed-by-hq.svg)](https://hq.rhizomatics.org.uk/) [![Home Assistant Marketplace][marketplacebadge]][marketplace] [![Quality scale: Platinum (self-assessed)](https://img.shields.io/badge/quality%20scale-platinum%20(self--assessed)-8fa3ad)](https://github.com/rhizomatics/camera_autonotify/blob/main/custom_components/camera_autonotify/quality_scale.yaml)
<!-- ha-marketplace:exclude-start -->
[![CI](https://github.com/rhizomatics/camera_autonotify/actions/workflows/ci.yml/badge.svg)](https://github.com/rhizomatics/camera_autonotify/actions/workflows/ci.yml)
[![Github Deploy](https://github.com/rhizomatics/camera_autonotify/actions/workflows/deploy.yml/badge.svg?branch=main)](https://github.com/rhizomatics/camera_autonotify/actions/workflows/deploy.yml)
<!-- ha-marketplace:exclude-end -->

<img src="https://camera-autonotify.rhizomatics.org.uk/assets/images/icon.png" width="128" height="128" alt="Camera Auto Notify logo">
Easy security camera notifications see in Home Assistant, with no blueprint, automations or YAML. Supports Frigate's GenAI features, has rich licence plate functionality, and can notify when cameras are down. Best paired with [Supernotify](https://supernotify.rhizomatics.org.uk) for all the features.

> 🌐 **Deutsch · English · Español · Français · हिन्दी · Italiano · Português · Português (Brasil)**

## Integrations

So far there are four supported sources to drive notifications:

-  [Frigate](https://frigate.video): every camera is found and set up by itself, and each Frigate review is sent as a notification with its snapshot, tapped to play the clip.

- [anpr2mqtt](https://anpr2mqtt.rhizomatics.org.uk) images detected on FTP or NAS "landing zones" when images uploaded by cameras, usually for ANPR/ALPR, but can be for any reason. Can also OCR into images, for example detecting `forward` or `backward` on an ANPR camera image. Images are picked up from MQTT, and some of the advanced `anpr2mqtt` features like plate tracking, DVLA lookup, known plate patterns are available now inside Camera Auto Notify.

- [Home Assistant Image Processing](https://www.home-assistant.io/integrations/image_processing/) integrations, such as OpenALPR, scanning any Home Assistant camera, a Frigate one included: plates by `found_plate` events, faces by `detect_face`. See [Image Processing](./usage/image_processing.md).

- [ONVIF](https://www.home-assistant.io/integrations/onvif/) cameras, by the events they report themselves, such as motion, a person or a line crossed. Each camera is found automatically, but since a camera's own detection is often noisy or unreliable, none of its events is notified until you choose it. See [ONVIF Cameras](./usage/onvif.md).

Other camera integrations may follow, possibly UniFi Protect or Viseron.

Whatever the source, the same set of options are available for configuring notifications, checking cameras are up, and [detecting vehicles](usage/vehicles.md)

!!! tip "Quick Start"
    Use the [Quick Start](./configuration/quick_start.md) to get it up and running in your home.


### Frigate Health Checks

The integration also notifies when a Frigate server stops responding, and when a camera stops sending Frigate video, once a few retries have failed, and again when it's back. Both are on to begin with, set in the *Frigate health check* section of *Global Settings*, and each camera's *Notify when offline*. Cameras switched off on purpose, by their PoE port, a smart plug or a schedule, can be kept quiet with *Powered by*. See [Health Check](https://camera-autonotify.rhizomatics.org.uk/usage/health/).


## Moving From the Frigate Blueprint

Camera Auto Notify can replace the
[Frigate Notifications blueprint](https://github.com/SgtBatten/HA_blueprints/tree/main/Frigate_Camera_Notifications) for review notifications. Every camera is set up for you, so there's nothing to copy across camera by camera, though any filters changed from the blueprint's defaults need setting again, and some of its defaults differ here. Disable the blueprint's automations once the cameras are set up, or you'll be told twice.

See [Migrating from Frigate Blueprint](https://camera-autonotify.rhizomatics.org.uk/configuration/migrating/) for the steps, where each blueprint input is now, the defaults that differ, what isn't offered yet, and what's new.

## Other Notification Tools

If you liked this try [Appliance Auto Notify](https://appliance-autonotify.rhizomatics.org.uk) - Live activities on your phone for dishwashers, robot vacuums, power monitors etc with no config, no YAML, no blueprints, no automations.

[marketplace]: https://www.home-assistant.io/integrations/marketplace
[marketplacebadge]: https://img.shields.io/badge/Home%20Assistant-Marketplace-blue.svg
