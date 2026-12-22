"""Constants for Camera Auto Notify"""

from typing import Final

DOMAIN: Final[str] = "camera_autonotify"
SUPERNOTIFY_DOMAIN: Final[str] = "supernotify"
FRIGATE_DOMAIN: Final[str] = "frigate"
# Frigate's types of event, for a notification's source
FRIGATE_REVIEW: Final[str] = "review"
FRIGATE_EVENT: Final[str] = "event"
# anpr2mqtt's type of event for a plate read, for a notification's source
ANPR2MQTT_SIGHTING: Final[str] = "sighting"

# the one entry that isn't a camera, Global Settings, holding what's found of each source, and whether it's set up
# without asking rather than offered as discovered
TYPE_DISCOVERY: Final[str] = "discovery"
CONF_FRIGATE_DISCOVER: Final[str] = "frigate_discover"
CONF_FRIGATE_SILENT: Final[str] = "frigate_silent"
CONF_ANPR2MQTT_DISCOVER: Final[str] = "anpr2mqtt_discover"
CONF_ANPR2MQTT_SILENT: Final[str] = "anpr2mqtt_silent"
CONF_IMAGE_PROCESSING_DISCOVER: Final[str] = "image_processing_discover"
CONF_IMAGE_PROCESSING_SILENT: Final[str] = "image_processing_silent"
CONF_ONVIF_DISCOVER: Final[str] = "onvif_discover"
# of earlier versions, one choice for Frigate's cameras and image processing entities alike, set up without asking
# when on, still followed until Global Settings are saved again
CONF_AUTO_DISCOVER: Final[str] = "auto_discover"
# whether Frigate zones are offered too, each with a device of its own like a camera's, but off to begin with, since
# a zone is part of a camera's view and so mostly covered by the camera's own notifications
CONF_DISCOVER_ZONES: Final[str] = "discover_zones"

# what each entry notifies for, a camera, or a zone, which may be in the view of more than one camera
TYPE_CAMERA: Final[str] = "camera"
TYPE_ZONE: Final[str] = "zone"
# the integration a camera comes from, its own entry for the server or system, and the camera's or zone's name
# as that integration gives it
CONF_SOURCE: Final[str] = "source"
SOURCE_FRIGATE: Final[str] = "frigate"
CONF_SOURCE_ENTRY_ID: Final[str] = "source_entry_id"
CONF_SOURCE_NAME: Final[str] = "source_name"

# number plates read by anpr2mqtt, one entry for each of its cameras and events, its sensor by its unique id as the
# source name, and the MQTT entry as the source entry
TYPE_ANPR: Final[str] = "anpr"
SOURCE_ANPR2MQTT: Final[str] = "anpr2mqtt"
# anpr2mqtt's other events, with no target, such as a face or a scene change, each an event entity, one entry for each,
# by its unique id, not the same again within the quiet period
TYPE_ANPR_EVENT: Final[str] = "anpr_event"
DEFAULT_EVENT_QUIET_PERIOD: Final[int] = 30
# an image processing entity of Home Assistant's, such as OpenALPR's, as a source of its own, its own scans of its own
# camera notified: what it's notified of, plates or faces, by its device class, the camera whose image is notified, the
# same plate or face not again within the quiet period, and the priority of a face, a plate's being by the vehicle rules
TYPE_IMAGE_PROCESSING: Final[str] = "image_processing"
SOURCE_IMAGE_PROCESSING: Final[str] = "image_processing"
CONF_IMAGE_PROCESSING_EVENTS: Final[str] = "image_processing_events"
CONF_CAMERA_ENTITY: Final[str] = "camera_entity"
CONF_QUIET_PERIOD: Final[str] = "quiet_period"
DEFAULT_QUIET_PERIOD: Final[int] = 300
# an ONVIF camera's own events, such as motion, by the entities of Home Assistant's ONVIF integration, one entry for each
# camera, notifying only the events chosen, none to begin with, by their entities' unique ids, every kind of motion or
# the same event not again within the quiet period
ONVIF_DOMAIN: Final[str] = "onvif"
TYPE_ONVIF: Final[str] = "onvif"
SOURCE_ONVIF: Final[str] = "onvif"
CONF_ONVIF_EVENTS: Final[str] = "onvif_events"
DEFAULT_ONVIF_QUIET_PERIOD: Final[int] = 60
# LLM Vision, a vision analysis service: what a source saw sent to it, and notified from its answer, by its image and
# video analyzers, each with its provider and model, and for each camera which of its reviews are sent, by severity,
# or for an ONVIF or anpr2mqtt camera which of its events. Up to 1.4.0-beta8, in Global Settings, switched on or off
# for every camera, now only whether its analyzers are made
LLMVISION_DOMAIN: Final[str] = "llmvision"
CONF_LLMVISION_USE: Final[str] = "llmvision_use"
CONF_LLMVISION_PROVIDER: Final[str] = "llmvision_provider"
CONF_LLMVISION_MODEL: Final[str] = "llmvision_model"
# how many frames of a Frigate review's clips are sent, those with the most movement, and how wide each image is
# scaled to: more and wider see more, such as a thin tool, but cost more tokens
CONF_LLMVISION_FRAMES: Final[str] = "llmvision_frames"
CONF_LLMVISION_WIDTH: Final[str] = "llmvision_width"
DEFAULT_LLMVISION_FRAMES: Final[int] = 3
DEFAULT_LLMVISION_WIDTH: Final[int] = 1280
CONF_LLMVISION_SEND: Final[str] = "llmvision_send"
CONF_ONVIF_LLMVISION_EVENTS: Final[str] = "onvif_llmvision_events"
# an anpr2mqtt camera's plate and other events whose notifications LLM Vision describes, by the unique ids of their
# entries, the same in each entry of the camera
CONF_LLMVISION_EVENTS: Final[str] = "llmvision_events"
# where the camera has no Frigate GenAI summaries, its alerts, and otherwise nothing
LLMVISION_SEND_AUTO: Final[str] = "auto"
LLMVISION_SEND_ALERTS: Final[str] = "alerts"
LLMVISION_SEND_ALL: Final[str] = "alerts_and_detections"
LLMVISION_SEND_NONE: Final[str] = "none"
LLMVISION_SENDS: Final[tuple[str, ...]] = (
    LLMVISION_SEND_AUTO,
    LLMVISION_SEND_ALERTS,
    LLMVISION_SEND_ALL,
    LLMVISION_SEND_NONE,
)
# who said what GenAI said of a review, passed on to Supernotify, Frigate's own being the tracker's
GENAI_LLMVISION: Final[str] = "llmvision"
# a vision analyzer, an entry of its own, which Camera Auto Notify sends what a source saw to, and whose answer may
# update or decide its notification. Each is of a vision analysis service, so far only LLM Vision, and of one kind,
# an image analyzer, sent a snapshot, or a video analyzer, sent a clip, a Frigate review's own or a few seconds of a
# camera's stream. LLM Vision's two are made by themselves once it's installed, unless Global Settings says not to.
# Each camera chooses one by its entry, or with none chosen, the first of the kind its source takes by default
TYPE_IMAGE_ANALYZER: Final[str] = "image_analyzer"
TYPE_VIDEO_ANALYZER: Final[str] = "video_analyzer"
ANALYZER_TYPES: Final[tuple[str, ...]] = (TYPE_IMAGE_ANALYZER, TYPE_VIDEO_ANALYZER)
CONF_VISION_ANALYZER: Final[str] = "vision_analyzer"
CONF_ANALYZER_SERVICE: Final[str] = "analyzer_service"
VISION_LLMVISION: Final[str] = LLMVISION_DOMAIN
VISION_SERVICES: Final[tuple[str, ...]] = (VISION_LLMVISION,)
CONF_LLMVISION_DISCOVER: Final[str] = "llmvision_discover"
# how a camera's reviews or events go through its analyzer: not at all, held for the analysis before the first
# notification, or notified first and the analysis following as an update. Held, the first notification waits up to
# the analysis wait, and is sent as it is if the analyzer hasn't answered by then, or fails, its answer then an update
# when it comes. Whether a snapshot or a clip is analysed is the analyzer's kind
CONF_VISION_FLOW: Final[str] = "vision_flow"
VISION_FLOW_NONE: Final[str] = "none"
VISION_FLOW_WAIT: Final[str] = "wait"
VISION_FLOW_AFTER: Final[str] = "notify_first"
VISION_FLOWS: Final[tuple[str, ...]] = (VISION_FLOW_NONE, VISION_FLOW_WAIT, VISION_FLOW_AFTER)
# the flows of 1.4.0-beta8, held for the image or the clip, now the analyzer's kind
VISION_FLOWS_BEFORE: Final[dict[str, str]] = {"image_first": TYPE_IMAGE_ANALYZER, "clip_first": TYPE_VIDEO_ANALYZER}
CONF_VISION_WAIT: Final[str] = "vision_wait"
DEFAULT_VISION_WAIT: Final[int] = 15
# a video analyzer's seconds of a camera's stream recorded as the clip, for a source with no clip of its own, such as
# an ONVIF camera
CONF_VISION_CLIP_SECONDS: Final[str] = "vision_clip_seconds"
DEFAULT_VISION_CLIP_SECONDS: Final[int] = 5
# an ONVIF camera's and an anpr2mqtt camera's events analysed: as ONVIF's were, held for the analysis, since a
# camera's own detection is noisy, and as anpr2mqtt's were, notified first, since it's already read a plate or face,
# both by an image analyzer by default, and a Frigate review notified first, by a video analyzer, its clip
DEFAULT_ONVIF_VISION_FLOW: Final[str] = VISION_FLOW_WAIT
DEFAULT_ANPR_VISION_FLOW: Final[str] = VISION_FLOW_AFTER
# the camera of a primary integration, such as Frigate, that sees what anpr2mqtt reads plates from, chosen by itself
# unless set
CONF_LINKED_CAMERA_AUTO: Final[str] = "linked_camera_auto"
CONF_LINKED_CAMERA: Final[str] = "linked_camera"
# each kind of vehicle, with a priority or no delivery, and its own Supernotify scenarios
KIND_DANGEROUS: Final[str] = "dangerous"
KIND_UNKNOWN: Final[str] = "unknown"
KIND_KNOWN: Final[str] = "known"
KIND_IGNORED: Final[str] = "ignored"
KINDS: Final[tuple[str, ...]] = (KIND_DANGEROUS, KIND_UNKNOWN, KIND_KNOWN, KIND_IGNORED)
CONF_KIND_PRIORITIES: Final[dict[str, str]] = {kind: f"priority_{kind}" for kind in KINDS}
CONF_KIND_SCENARIOS: Final[dict[str, str]] = {kind: f"scenarios_{kind}" for kind in KINDS}
# beyond the priorities, the priority anpr2mqtt gives the vehicle's target or group, or no delivery at all
VEHICLE_PRIORITY_SOURCE: Final[str] = "anpr2mqtt"
VEHICLE_NO_DELIVERY: Final[str] = "none"
VEHICLE_PRIORITY_DEFAULTS: Final[dict[str, str]] = {
    KIND_DANGEROUS: "critical",
    KIND_UNKNOWN: "high",
    KIND_KNOWN: VEHICLE_PRIORITY_SOURCE,
    KIND_IGNORED: VEHICLE_NO_DELIVERY,
}

# the filters and timing of a camera or zone, named as the tracker's settings
CONF_SEVERITIES: Final[str] = "severities"
CONF_LABELS: Final[str] = "labels"
CONF_ZONES: Final[str] = "zones"
CONF_ZONE_MULTI: Final[str] = "zone_multi"
CONF_ZONE_ORDER: Final[str] = "zone_order"
CONF_COOLDOWN: Final[str] = "cooldown"
CONF_INITIAL_DELAY: Final[str] = "initial_delay"
CONF_FINAL_UPDATE: Final[str] = "final_update"
CONF_FINAL_DELAY: Final[str] = "final_delay"
CONF_TIMEOUT: Final[str] = "timeout"
CONF_ALERT_ONCE: Final[str] = "alert_once"
CONF_UPDATE_SUB_LABEL: Final[str] = "update_sub_label"
# what starts a notification, reviews only or objects no review has yet too, and how long to wait for a review first
CONF_NOTIFY_FROM: Final[str] = "notify_from"
CONF_REVIEW_WAIT: Final[str] = "review_wait"
# the image of each notification, served by Frigate through the Frigate integration's notification proxy, the snapshot
# with the object's box drawn on by Frigate to begin with, or the whole snapshot, or cropped to the object, or else the
# smaller thumbnail, or an animated preview made from the recordings
CONF_IMAGE: Final[str] = "image"
IMAGE_SNAPSHOT: Final[str] = "snapshot"
IMAGE_SNAPSHOT_BOX: Final[str] = "snapshot_box"
IMAGE_SNAPSHOT_CROP: Final[str] = "snapshot_crop"
IMAGE_THUMBNAIL: Final[str] = "thumbnail"
IMAGE_PREVIEW: Final[str] = "preview"
IMAGES: Final[tuple[str, ...]] = (
    IMAGE_SNAPSHOT,
    IMAGE_SNAPSHOT_BOX,
    IMAGE_SNAPSHOT_CROP,
    IMAGE_THUMBNAIL,
    IMAGE_PREVIEW,
)
DEFAULT_IMAGE: Final[str] = IMAGE_SNAPSHOT_BOX
# the image of what Frigate's GenAI adds, set in the global settings, the animated preview to begin with, being what
# GenAI looked at, and for each camera or zone, as the global settings unless chosen
CONF_GENAI_IMAGE: Final[str] = "genai_image"
DEFAULT_GENAI_IMAGE: Final[str] = IMAGE_PREVIEW
GENAI_IMAGE_GLOBAL: Final[str] = "global"
GENAI_IMAGES: Final[tuple[str, ...]] = (GENAI_IMAGE_GLOBAL, *IMAGES)
# the unit speeds are said in, chosen in the global settings, by Home Assistant's own to begin with
CONF_SPEED_UNIT: Final[str] = "speed_unit"
SPEED_AUTO: Final[str] = "auto"
SPEED_KMH: Final[str] = "kmh"
SPEED_MPH: Final[str] = "mph"
SPEED_UNITS: Final[tuple[str, ...]] = (SPEED_AUTO, SPEED_KMH, SPEED_MPH)
# countries whose roads are signed in miles an hour, whatever Home Assistant's own unit system, which in the UK is
# mostly metric
MPH_COUNTRIES: Final[frozenset[str]] = frozenset({"GB", "US", "LR", "MM", "IM", "JE", "GG"})
# the actions on a notification, as buttons on a phone, chosen in the global settings, or by each camera or zone
CONF_ACTIONS: Final[str] = "actions"
CONF_ACTIONS_GLOBAL: Final[str] = "actions_global"
ACTION_KEEP: Final[str] = "keep"
ACTION_SEEN: Final[str] = "seen"
ACTION_PLUS: Final[str] = "plus"
ACTION_EXPORT: Final[str] = "export"
# a plate in no vehicle category added to the known vehicles, with a description typed on the phone
ACTION_KNOWN: Final[str] = "known_vehicle"
ACTIONS: Final[tuple[str, ...]] = (ACTION_KEEP, ACTION_SEEN, ACTION_PLUS, ACTION_EXPORT, ACTION_KNOWN)
# exporting a recording only when chosen, being heavier than the others, and a button fewer where a phone has few
DEFAULT_ACTIONS: Final[tuple[str, ...]] = (ACTION_KEEP, ACTION_SEEN, ACTION_PLUS, ACTION_KNOWN)
SEVERITIES: Final[tuple[str, ...]] = ("alert", "detection")
# what Frigate's generative AI adds, the review summaries and object descriptions, named as the tracker's settings
CONF_SUMMARIES: Final[str] = "summaries"
CONF_MIN_THREAT_LEVEL: Final[str] = "min_threat_level"
CONF_DESCRIPTIONS: Final[str] = "descriptions"
CONF_UNREVIEWED_DESCRIPTIONS: Final[str] = "unreviewed_descriptions"
CONF_GENAI_WAIT: Final[str] = "genai_wait"
# what AI analysis adds long after what it describes ended, Frigate's GenAI or a vision analysis service's: from when
# it's said how long ago, and from when it's late, with a priority of its own, or none, and Supernotify scenarios added
CONF_LATE_SAID_AFTER: Final[str] = "late_said_after"
CONF_LATE_AFTER: Final[str] = "late_after"
CONF_LATE_PRIORITY: Final[str] = "late_priority"
CONF_LATE_SCENARIOS: Final[str] = "late_scenarios"
LATE_UNCHANGED: Final[str] = "unchanged"
LATE_NO_DELIVERY: Final[str] = "none"
DEFAULT_LATE_SAID_AFTER: Final[int] = 120
DEFAULT_LATE_AFTER: Final[int] = 300
# Supernotify's priorities, most urgent first
PRIORITIES: Final[tuple[str, ...]] = ("critical", "high", "medium", "low", "minimum")
LATE_PRIORITIES: Final[tuple[str, ...]] = (LATE_UNCHANGED, *PRIORITIES, LATE_NO_DELIVERY)
# the priority of each of Frigate's threat levels, normal, suspicious and critical, by their setting
CONF_THREAT_PRIORITIES: Final[tuple[str, ...]] = ("priority_normal", "priority_suspicious", "priority_critical")
THREAT_PRIORITY_DEFAULTS: Final[tuple[str, ...]] = ("medium", "high", "critical")

# the health check of each Frigate server, a setting of the discovery entry: how often it's checked, and after a
# failed check, how many more tries, the first after the backoff and each after twice the one before, before its
# failure is notified
CONF_HEALTH_CHECK: Final[str] = "health_check"
CONF_HEALTH_INTERVAL: Final[str] = "health_interval"
CONF_HEALTH_RETRIES: Final[str] = "health_retries"
CONF_HEALTH_BACKOFF: Final[str] = "health_backoff"
# what each of Frigate's objects is called in a notification, a setting of the discovery entry, for every camera and
# zone, as a list of the object as Frigate names it and what to call it instead, such as `car` as `Vehicle`
CONF_OBJECT_NAMES: Final[str] = "object_names"
CONF_OBJECT: Final[str] = "object"
# a camera's own setting, to notify when Frigate has no video from it, timed as the health check of its server
CONF_STATUS_CHECK: Final[str] = "status_check"
# what powers a camera, such as its PoE port or smart plug, or a schedule of when it's meant to be on, so it's only
# checked while that's on, and not until the grace has passed since it came on, for the camera to start up
CONF_POWER_ENTITY: Final[str] = "power_entity"
CONF_POWER_GRACE: Final[str] = "power_grace"
POWER_DOMAINS: Final[tuple[str, ...]] = ("switch", "binary_sensor", "input_boolean", "schedule")
DEFAULT_POWER_GRACE: Final[int] = 180

# a summary of the hours before, made by Frigate's GenAI from their reviews, a setting of the discovery entry: sent
# automatically when Frigate makes review summaries, or always, or never, every so many hours from a time of day, to
# the deliveries chosen, and if chosen, only when a review in those hours raised a concern
CONF_SUMMARY_MODE: Final[str] = "summary_mode"
CONF_SUMMARY_TIME: Final[str] = "summary_time"
CONF_SUMMARY_INTERVAL: Final[str] = "summary_interval"
CONF_SUMMARY_CONCERNS: Final[str] = "summary_concerns_only"
CONF_SUMMARY_DELIVERIES: Final[str] = "summary_deliveries"
# how many more times Frigate is asked for a report it failed to make, before its failure is notified
CONF_SUMMARY_RETRIES: Final[str] = "summary_retries"
DEFAULT_SUMMARY_RETRIES: Final[int] = 3
MAX_SUMMARY_RETRIES: Final[int] = 10
SUMMARY_AUTO: Final[str] = "auto"
SUMMARY_ON: Final[str] = "on"
SUMMARY_OFF: Final[str] = "off"
SUMMARY_MODES: Final[tuple[str, ...]] = (SUMMARY_AUTO, SUMMARY_ON, SUMMARY_OFF)
DEFAULT_SUMMARY_TIME: Final[str] = "00:05:00"
# hours between summaries, each dividing a day, so they fall at the same times every day
SUMMARY_INTERVALS: Final[tuple[int, ...]] = (1, 2, 3, 4, 6, 8, 12, 24)
DEFAULT_SUMMARY_INTERVAL: Final[int] = 24

# a rule, a subentry of the discovery entry, that changes how any notification whose message it matches is sent
SUBENTRY_RULE: Final[str] = "rule"
# a category of vehicles, by its plates, a subentry of the global settings as rules are
SUBENTRY_PLATES: Final[str] = "plate_category"
CONF_PLATE_KIND: Final[str] = "kind"
CONF_PLATE_IGNORE: Final[str] = "ignore"
CONF_PLATE_DESCRIPTION: Final[str] = "description"
CONF_PLATE_ICON: Final[str] = "icon"
CONF_PLATE_LOOKUP: Final[str] = "lookup"
CONF_PLATES: Final[str] = "plates"
# the pre-defined vehicle rules, their condition fixed by a plate's category, a priority and scenarios for each, set
# in the global settings
# a vehicle seen with no plate read is unreadable, and that's a rule of its own
VEHICLE_RULES: Final[tuple[str, ...]] = ("known", "dangerous", "unknown", "unreadable")
CONF_VEHICLE_PRIORITIES: Final[dict[str, str]] = {kind: f"vehicle_priority_{kind}" for kind in VEHICLE_RULES}
CONF_VEHICLE_SCENARIOS: Final[dict[str, str]] = {kind: f"vehicle_scenarios_{kind}" for kind in VEHICLE_RULES}
VEHICLE_RULE_PRIORITIES: Final[dict[str, str]] = {
    "known": "medium",
    "dangerous": "critical",
    "unknown": "high",
    "unreadable": "high",
}
# what Frigate tracks that has a plate, a review of which with none read is of an unreadable vehicle
VEHICLE_OBJECTS: Final[frozenset[str]] = frozenset({"car", "motorcycle", "bus", "truck", "van"})
# forgetting the DVLA's key, which is kept in the entry's data, never shown again once set
CONF_DVLA_API_KEY_CLEAR: Final[str] = "dvla_api_key_clear"
# the key typed, or the one set, tried with the DVLA, rather than the settings saved
CONF_DVLA_API_KEY_TEST: Final[str] = "dvla_api_key_test"
# the category the Known vehicle button adds a plate to, made if it isn't there
CONF_KNOWN_CATEGORY: Final[str] = "known_category"
DEFAULT_KNOWN_CATEGORY: Final[str] = "Known vehicles"
# an image processing source's minimum confidence, as a percentage
CONF_IMAGE_PROCESSING_CONFIDENCE: Final[str] = "image_processing_confidence"
DEFAULT_IMAGE_PROCESSING_CONFIDENCE: Final[int] = 80
# a camera's Last notification snapshot camera entity, for a dashboard
CONF_LAST_SNAPSHOT: Final[str] = "last_snapshot"
# an archive of anpr2mqtt's config and data folders, uploaded to import from
CONF_ANPR2MQTT_ARCHIVE: Final[str] = "anpr2mqtt_archive"
# how long a snapshot is waited for
SNAPSHOT_TIMEOUT: Final[float] = 10
# fired for each sighting of a plate, as OpenALPR's `image_processing.found_plate` with more
EVENT_VEHICLE: Final[str] = "camera_autonotify_vehicle"
# whether that event is fired, off unless asked for, since it carries the plate, which the recorder then keeps
CONF_VEHICLE_EVENTS: Final[str] = "vehicle_events"
# an anpr2mqtt source's, whether its sightings keep anpr2mqtt's own classification, history and lookup, or are
# classified here
CONF_ANPR_OWN_CLASSIFICATION: Final[str] = "anpr_own_classification"
# whether each plate's visits are tracked, its sightings kept and what they say of it notified
CONF_TRACK_VISITS: Final[str] = "track_visits"
# the visit history: a sighting within this many seconds of the last isn't a new visit, and how long it's kept
CONF_MIN_VISIT_GAP: Final[str] = "min_visit_gap"
DEFAULT_MIN_VISIT_GAP: Final[int] = 300
CONF_HISTORY_DAYS: Final[str] = "history_days"
DEFAULT_HISTORY_DAYS: Final[int] = 365
# a close-up of a plate Frigate read with a score below this, as a percentage, attached to e-mail beside the
# snapshot, where no vehicle category has the plate and Frigate gives it no name. 0 never
CONF_PLATE_IMAGE_BELOW: Final[str] = "plate_image_below"
DEFAULT_PLATE_IMAGE_BELOW: Final[int] = 95
# looking a plate up with a vehicle register, the DVLA's to begin with
CONF_DVLA_API_KEY: Final[str] = "dvla_api_key"
CONF_LOOKUP_CACHE_HOURS: Final[str] = "lookup_cache_hours"
DEFAULT_LOOKUP_CACHE_HOURS: Final[int] = 24
CONF_MATCH: Final[str] = "match"
CONF_PATTERN: Final[str] = "pattern"
CONF_PRIORITY: Final[str] = "priority"
CONF_SILENCE: Final[str] = "silence"
CONF_SCENARIOS: Final[str] = "scenarios"
CONF_REMOVE: Final[str] = "remove"
MATCH_STARTS_WITH: Final[str] = "starts_with"
MATCH_CONTAINS: Final[str] = "contains"
MATCH_REGEX: Final[str] = "regex"
MATCHES: Final[tuple[str, ...]] = (MATCH_STARTS_WITH, MATCH_CONTAINS, MATCH_REGEX)

# as the `target` and `custom_target` of supernotify.notify
CONF_TARGET: Final[str] = "target"
CONF_CUSTOM_TARGET: Final[str] = "custom_target"
CONF_DELIVERIES: Final[str] = "deliveries"
# notify entities, used only without Supernotify
CONF_TARGETS: Final[str] = "targets"

# the global settings entry's title, which the user can change, entry titles not being translated
DISCOVERY_TITLE: Final[str] = "Global Settings"
# its title before 0.5.0, taken as not chosen by the user, so renamed
DISCOVERY_TITLE_BEFORE: Final[str] = "Automatic discovery"
